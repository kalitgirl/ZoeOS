/* RC93 registration experiment; same algorithm used for candidate generation.
 * Node CLI reads the pinned source from a local checkout. No network or dependencies.
 * Not a production renderer. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const gitBlob = bytes => crypto.createHash('sha1').update(Buffer.from('blob '+bytes.length+'\0')).update(bytes).digest('hex');
function registration(headData,candidates,refined=false) {
 const chars="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function un64(s){s=s.replace(/^data:image\/png;base64,/,"").replace(/\s/g,"");const out=new Uint8Array(Math.floor(s.length*3/4));let n=0,bits=0,val=0;for(const c of s){if(c==="=")break;const v=chars.indexOf(c);if(v<0)throw Error("base64");val=(val<<6)|v;bits+=6;if(bits>=8){bits-=8;out[n++]=(val>>bits)&255;}}return out.subarray(0,n)}
 function b64(a){let out="";for(let i=0;i<a.length;i+=3){const v=(a[i]<<16)|((a[i+1]||0)<<8)|(a[i+2]||0);out+=chars[(v>>18)&63]+chars[(v>>12)&63]+(i+1<a.length?chars[(v>>6)&63]:"=")+(i+2<a.length?chars[v&63]:"=")}return out}
 function concat(...a){const out=new Uint8Array(a.reduce((s,x)=>s+x.length,0));let i=0;for(const x of a){out.set(x,i);i+=x.length}return out}
 function u32(n){return Uint8Array.of(n>>>24,(n>>>16)&255,(n>>>8)&255,n&255)}
 function get32(a,i){return (a[i]*16777216+(a[i+1]<<16)+(a[i+2]<<8)+a[i+3])>>>0}
 function crc(a){let c=0xffffffff;for(const x of a){c^=x;for(let k=0;k<8;k++)c=(c>>>1)^((c&1)?0xedb88320:0)}return (c^0xffffffff)>>>0}
 function adler(a){let x=1,y=0;for(const v of a){x=(x+v)%65521;y=(y+x)%65521}return ((y<<16)|x)>>>0}
 function inflate(data,size){let bit=16,pos=0;const out=new Uint8Array(size);
   function read(n){let v=0;for(let i=0;i<n;i++,bit++){if(bit>=data.length*8-32)throw Error("deflate truncated");v|=((data[bit>>3]>>(bit&7))&1)<<i}return v}
   function table(lens){const counts=Array(16).fill(0),next=Array(16).fill(0),lookup=Array.from({length:16},()=>new Map());for(const n of lens)if(n)counts[n]++;let c=0;for(let n=1;n<=15;n++){c=(c+counts[n-1])*2;next[n]=c}lens.forEach((n,s)=>{if(n)lookup[n].set(next[n]++,s)});return lookup}
   function symbol(t){let c=0;for(let n=1;n<=15;n++){c=(c<<1)|read(1);if(t[n].has(c))return t[n].get(c)}throw Error("huffman")}
   const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0],db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
   let last=0;while(!last){last=read(1);const type=read(2);if(type===0){bit=(bit+7)&~7;const n=read(16),nn=read(16);if((n^nn)!==65535||pos+n>size)throw Error("stored block");for(let i=0;i<n;i++)out[pos++]=read(8);continue}
     let lt,dt;if(type===1){lt=table(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8));dt=table(Array(32).fill(5))}
     else if(type===2){const nl=read(5)+257,nd=read(5)+1,nc=read(4)+4,order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15],cl=Array(19).fill(0);for(let i=0;i<nc;i++)cl[order[i]]=read(3);const ct=table(cl),lens=[];while(lens.length<nl+nd){const s=symbol(ct);if(s<16)lens.push(s);else {if(s===16&&!lens.length)throw Error("bad repeat");const n=s===16?read(2)+3:s===17?read(3)+3:read(7)+11;const v=s===16?lens.at(-1):0;for(let i=0;i<n;i++)lens.push(v)}}if(lens.length!==nl+nd)throw Error("code count");lt=table(lens.slice(0,nl));dt=table(lens.slice(nl));}else throw Error("block type");
     for(;;){const s=symbol(lt);if(s<256){if(pos>=size)throw Error("size");out[pos++]=s;continue}if(s===256)break;const k=s-257;if(k<0||k>=lb.length)throw Error("length");const n=lb[k]+read(le[k]),d=symbol(dt);if(d>=db.length)throw Error("distance");const dist=db[d]+read(de[d]);if(dist>pos||pos+n>size)throw Error("copy");for(let i=0;i<n;i++){out[pos]=out[pos-dist];pos++}}
   }if(pos!==size||adler(out)!==get32(data,data.length-4))throw Error("inflate size/checksum");return out
 }
 function decode(s){const png=un64(s);if(get32(png,0)!==0x89504e47)throw Error("png magic");let off=8,w,h,channels,ids=[];while(off+12<=png.length){const n=get32(png,off),type=String.fromCharCode(...png.subarray(off+4,off+8)),data=png.subarray(off+8,off+8+n);if(off+12+n>png.length||crc(png.subarray(off+4,off+8+n))!==get32(png,off+8+n))throw Error("png crc");if(type==="IHDR"){w=get32(data,0);h=get32(data,4);channels=data[9]===6?4:data[9]===2?3:0;if(!channels||data[8]!==8||data[12]!==0||w*h>2000000)throw Error("unsupported png")}if(type==="IDAT")ids.push(data);off+=n+12;if(type==="IEND")break}const stride=w*channels,raw=inflate(concat(...ids),h*(stride+1)),pixels=new Uint8Array(w*h*4),rows=new Uint8Array(w*h*channels);let p=0;
   function paeth(a,b,c){const v=a+b-c,pa=Math.abs(v-a),pb=Math.abs(v-b),pc=Math.abs(v-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c}
   for(let y=0;y<h;y++){const filter=raw[p++];for(let x=0;x<stride;x++){const i=y*stride+x,a=x>=channels?rows[i-channels]:0,b=y?rows[i-stride]:0,c=y&&x>=channels?rows[i-stride-channels]:0;rows[i]=(raw[p++]+(filter===0?0:filter===1?a:filter===2?b:filter===3?(a+b)>>1:filter===4?paeth(a,b,c):(()=>{throw Error("filter")})()))&255}}
   for(let i=0,j=0;i<rows.length;i+=channels,j+=4){pixels[j]=rows[i];pixels[j+1]=rows[i+1];pixels[j+2]=rows[i+2];pixels[j+3]=channels===4?rows[i+3]:255}return {w,h,pixels}
 }
 function png(img){const {w,h,pixels}=img;const raw=new Uint8Array(h*(w*4+1));for(let y=0;y<h;y++)raw.set(pixels.subarray(y*w*4,(y+1)*w*4),y*(w*4+1)+1);const blocks=[Uint8Array.of(0x78,0x01)];for(let i=0;i<raw.length;i+=65535){const b=raw.subarray(i,i+65535),n=b.length;blocks.push(Uint8Array.of(i+n===raw.length?1:0,n&255,n>>>8,(~n)&255,((~n)>>>8)&255),b)}blocks.push(u32(adler(raw)));function chunk(name,data){const body=concat(Uint8Array.from(name,c=>c.charCodeAt(0)),data);return concat(u32(data.length),body,u32(crc(body)))}return b64(concat(Uint8Array.of(137,80,78,71,13,10,26,10),chunk("IHDR",concat(u32(w),u32(h),Uint8Array.of(8,6,0,0,0))),chunk("IDAT",concat(...blocks)),chunk("IEND",new Uint8Array(0))))}
 const original=decode(headData);if(original.w!==136||original.h!==147)throw Error("head size");
 const {w,h,pixels}=original, mask=new Float32Array(w*h), skin=new Float32Array(pixels.length);
 for(let i=0;i<pixels.length;i++)skin[i]=pixels[i];
 // Manually selected mouth-only region in the actual v5.10 head-local space.
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const r=Math.hypot((x-68)/23,(y-126)/13);mask[y*w+x]=Math.min(1,Math.max(0,(1-r)/.23))}
 // Harmonic interpolation only inside the proposed lip mask. Hold the border and alpha fixed.
 for(let n=0;n<180;n++)for(let y=114;y<=138;y++)for(let x=46;x<=90;x++){const i=y*w+x;if(mask[i]===0)continue;for(let k=0;k<3;k++){const j=i*4+k;skin[j]=(skin[j-4]+skin[j+4]+skin[j-w*4]+skin[j+w*4])/4}}
 const under=new Uint8Array(pixels);for(let i=0;i<mask.length;i++)if(mask[i])for(let k=0;k<3;k++)under[i*4+k]=Math.round(pixels[i*4+k]*(1-mask[i])+skin[i*4+k]*mask[i]);
 function affine(src,dst){const [p,q,r]=src,[a,b,c]=dst;const ux=q[0]-p[0],uy=q[1]-p[1],vx=r[0]-p[0],vy=r[1]-p[1],det=ux*vy-uy*vx;if(Math.abs(det)<1)throw Error("degenerate source");const A=((b[0]-a[0])*vy-(c[0]-a[0])*uy)/det,B=((c[0]-a[0])*ux-(b[0]-a[0])*vx)/det,C=((b[1]-a[1])*vy-(c[1]-a[1])*uy)/det,D=((c[1]-a[1])*ux-(b[1]-a[1])*vx)/det;return [A,B,C,D,a[0]-A*p[0]-B*p[1],a[1]-C*p[0]-D*p[1]]}
 const landmarks={
  "parted-variant-b":{source:[[351,467],[1112,467],[735,803]],target:refined?[[52,122],[83,122],[68,132]]:[[52,125],[83,125],[68,135]]},
  "parted-teeth":{source:[[146,293],[1190,276],[670,619]],target:refined?[[52,122],[83,122],[68,132]]:[[52,125],[83,125],[68,134]]}
 };
 const output=[];
 for(const candidate of candidates){const src=decode(candidate.data),p=landmarks[candidate.name];if(src.w!==1280||src.h!==960)throw Error("candidate dimensions");
   const [A,B,C,D,tx,ty]=affine(p.source,p.target),det=A*D-B*C,composite=new Uint8Array(under);let changed=0,external=0,alphaChanged=0,drawn=0;
   // 4x4 supersampling at the target pixel footprint; premultiplied alpha.
   for(let y=114;y<=138;y++)for(let x=46;x<=90;x++){const i=y*w+x;if(!mask[i])continue;let sum=[0,0,0,0];for(let j=0;j<4;j++)for(let k=0;k<4;k++){const X=x+(k+.5)/4-.5-tx,Y=y+(j+.5)/4-.5-ty,sx=Math.round((D*X-B*Y)/det),sy=Math.round((-C*X+A*Y)/det);if(sx<0||sy<0||sx>=src.w||sy>=src.h)continue;const n=(sy*src.w+sx)*4,alpha=src.pixels[n+3]/255;sum[3]+=alpha;const rgb=[src.pixels[n],src.pixels[n+1],src.pixels[n+2]];
     if(refined){
       // Selective lip-colour adjustment; suppress correction in dark cavity
       // and the brightest low-chroma highlights, preserving source detail.
       const t=Math.max(0,Math.min(1,(rgb[0]-125)/75));
       const highlight=1-Math.max(0,Math.min(1,(Math.min(...rgb)-165)/55))*.85;
       const d=candidate.name==="parted-variant-b"?[28,-4,-9]:[22,-31,-38];
       for(let ch=0;ch<3;ch++)rgb[ch]=Math.max(0,Math.min(255,rgb[ch]+d[ch]*t*highlight));
     }
     for(let ch=0;ch<3;ch++)sum[ch]+=rgb[ch]*alpha}
     const alpha=sum[3]/16*mask[i];if(alpha>0){drawn++;for(let ch=0;ch<3;ch++)composite[i*4+ch]=Math.round(under[i*4+ch]*(1-alpha)+sum[ch]/sum[3]*alpha)}
   }
   for(let i=0;i<mask.length;i++){let delta=false;for(let ch=0;ch<4;ch++)if(composite[i*4+ch]!==pixels[i*4+ch])delta=true;if(delta){changed++;if(!mask[i])external++}if(composite[i*4+3]!==pixels[i*4+3])alphaChanged++}
   if(external||alphaChanged||!drawn)throw Error("mouth isolation failed");
   const im={w,h,pixels:composite};const encoded=png(im);const roundtrip=decode(encoded);if(roundtrip.pixels.some((v,i)=>v!==composite[i]))throw Error("png roundtrip");output.push({name:candidate.name,sourceSha:candidate.sha,sourcePath:candidate.path,landmarks:p,affine:[A,B,C,D,tx,ty],changedPixels:changed,outsideMaskChanged:external,alphaChanged,drawnPixels:drawn,png:encoded,image:im})
 }

 function articulation(opening){
   if(typeof opening!=="number"||!Number.isFinite(opening)||opening<0||opening>1)throw Error("invalid opening");
   const end=output.find(v=>v.name==="parted-variant-b").image;
   const out=new Uint8Array(pixels);
   const blend=(a,b,t)=>a+(b-a)*t;
   const clamp=(a,l,h)=>Math.max(l,Math.min(h,a));
   const closedRows=[113,119,123.7,124.6,132,139];
   const openRows=[113,119.5,123.5,127,132,139];
   function mapY(y,from,to){
     if(y<=from[0]||y>=from.at(-1))return y;
     let i=0;while(i+1<from.length-1&&y>from[i+1])i++;
     return blend(to[i],to[i+1],(y-from[i])/(from[i+1]-from[i]));
   }
   const sample=(im,x,y,k)=>{const a=Math.floor(y),b=Math.min(h-1,a+1);return blend(im[(a*w+x)*4+k],im[(b*w+x)*4+k],y-a)};
   let minGap=Infinity,maxWarp=0;
   for(let y=113;y<139;y++)for(let x=46;x<=90;x++){
     const i=y*w+x,j=i*4;if(!mask[i])continue;
     // Motion vanishes smoothly at mouth corners and the feathered mask edge.
     const weight=clamp((16-Math.abs(x-68))/8,0,1)*mask[i];
     const dst=closedRows.map((r,k)=>blend(r,openRows[k],opening));
     minGap=Math.min(minGap,...dst.slice(1).map((v,k)=>v-dst[k]));
     const ya=blend(y,mapY(y,dst,closedRows),weight),yb=blend(y,mapY(y,dst,openRows),weight);
     maxWarp=Math.max(maxWarp,Math.abs(ya-y),Math.abs(yb-y));
     for(let k=0;k<3;k++)out[j+k]=opening===0?pixels[j+k]:opening===1?end.pixels[j+k]:
       Math.round(blend(sample(pixels,x,ya,k),sample(end.pixels,x,yb,k),opening));
   }
   let changed=0,external=0,alphaChanged=0,cavity=0;
   for(let i=0;i<w*h;i++){const j=i*4,x=i%w,y=Math.floor(i/w);
     if(out[j+3]!==pixels[j+3])alphaChanged++;
     if(out.subarray(j,j+4).some((val,k)=>val!==pixels[j+k])){changed++;if(!mask[i])external++;}
     if(x>=60&&x<=76&&y>=120&&y<=130&&out[j]<165&&out[j+1]<85)cavity++;
   }
   if(external||alphaChanged||minGap<=0)throw Error("articulation invariants");
   if(opening===0&&out.some((v,i)=>v!==pixels[i]))throw Error("neutral mismatch");
   if(opening===1&&out.some((v,i)=>v!==end.pixels[i]))throw Error("open mismatch");
   const im={w,h,pixels:out},encoded=png(im);
   if(decode(encoded).pixels.some((v,i)=>v!==out[i]))throw Error("roundtrip");
   return {opening,image:im,png:encoded,changedPixels:changed,outsideMaskChanged:external,alphaChanged,cavityPixels:cavity,minLandmarkGap:minGap,maxWarp};
 }


 function blink(im,left,right,refineLids=false){
   for(const x of [left,right])if(typeof x!=="number"||!Number.isFinite(x)||x<0||x>1)throw Error("invalid_blink");
   if(im.w!==136||im.h!==147||im.pixels.length!==136*147*4)throw Error("invalid_head");
   const {w,h,pixels}=im,out=new Uint8Array(pixels);
   const specs=[{cx:38,rx:24,close:left},{cx:99,rx:24,close:right}];
   const clamp=(v,a,b)=>Math.min(b,Math.max(a,v)),lerp=(a,b,t)=>a+(b-a)*t;
   function sample(x,y,k){y=clamp(y,0,h-1);const a=Math.floor(y),b=Math.min(h-1,a+1);return lerp(pixels[(a*w+x)*4+k],pixels[(b*w+x)*4+k],y-a)}
   for(const spec of specs){const {cx,rx,close}=spec;if(close===0)continue;
     for(let x=cx-rx;x<=cx+rx;x++){const d=Math.abs(x-cx)/rx,weight=clamp((1-d)/.2,0,1);if(!weight)continue;
       const curve=Math.sqrt(Math.max(0,1-((x-cx)/21)**2));
       // Estimated contour from the actual painted head. Translate the upper
       // five-pixel band without vertical compression; shrink the eye below it.
       const top=82-7*curve,band=5,lower=91+5*curve,closed=83+8*curve;
       const t=close*weight,nt=lerp(top,closed-band,t),nb=nt+band,bot=lerp(lower,closed+.8,t);
       for(let y=71;y<101;y++){
         let sy;
         if(y<nt){
           if(refineLids){
             const fringe=Math.min(3,top-70),shift=nt-top,edgeTop=top-fringe,destTop=edgeTop+shift;
             if(y>=destTop)sy=y-shift;
             else sy=70+(y-70)*(edgeTop-70)/(destTop-70);
           }else sy=70+(y-70)*(top-70)/(nt-70);
         }
         else if(y<nb)sy=top+y-nt;
         else if(y<bot&&bot>nb)sy=top+band+(y-nb)*(lower-top-band)/(bot-nb);
         else sy=lower+(y-bot)*(101-lower)/(101-bot);
         const i=(y*w+x)*4,edge=clamp(Math.min(y-70,101-y)/3,0,1)*weight;
         if(pixels[i+3]!==255)continue;
         for(let k=0;k<3;k++)out[i+k]=Math.round(lerp(pixels[i+k],sample(x,sy,k),edge));
         // Suppress residual iris chroma only within the closing aperture.
         const [red,green,blue]=out.subarray(i,i+3);
         if(refineLids&&y>=nb-1&&y<=bot+1&&blue>55&&blue>red*.85&&blue>green*1.35){
           const fade=clamp((close-.8)/.2,0,1);
           out[i+2]=Math.round(lerp(blue,Math.min(blue,red*.65,green*1.1+15),fade));
         }
       }
     }
   }
   return {w,h,pixels:out};
 }
 function blinkFrame(left,right,opening=0,refineLids=false){
   const im=blink(articulation(opening).image,left,right,refineLids),encoded=png(im);
   if(decode(encoded).pixels.some((v,i)=>v!==im.pixels[i]))throw Error("blink_png_roundtrip");
   return {image:im,png:encoded};
 }


 function gaze(im,dx,dy,left=0,right=0){
   for(const v of [dx,dy])if(typeof v!=="number"||!Number.isFinite(v)||Math.abs(v)>1)throw Error("invalid_gaze");
   for(const v of [left,right])if(typeof v!=="number"||!Number.isFinite(v)||v<0||v>1)throw Error("invalid_blink");
   if(im.w!==136||im.h!==147||im.pixels.length!==136*147*4)throw Error("invalid_head");
   const {w,h,pixels}=im,out=new Uint8Array(pixels);
   const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),ease=t=>t*t*(3-2*t);
   for(const [cx,closure] of [[39,left],[96,right]]){
     const attenuation=1-ease(closure);
     if(attenuation===0||(dx===0&&dy===0))continue;
     for(let y=82;y<=94;y++)for(let x=cx-15;x<=cx+15;x++){
       const radius=Math.hypot((x-cx)/15,(y-88)/7);
       if(radius>=1)continue;
       const i=(y*w+x)*4;
       if(pixels[i+3]!==255)continue;
       const weight=ease(clamp((1-radius)/.45,0,1))*attenuation;
       const sx=x-2.5*dx*weight,sy=y-1.5*dy*weight;
       const x0=Math.floor(sx),y0=Math.floor(sy),fx=sx-x0,fy=sy-y0;
       for(let k=0;k<3;k++){
         const a=pixels[(y0*w+x0)*4+k],b=pixels[(y0*w+x0+1)*4+k],c=pixels[((y0+1)*w+x0)*4+k],d=pixels[((y0+1)*w+x0+1)*4+k];
         out[i+k]=Math.round((a*(1-fx)+b*fx)*(1-fy)+(c*(1-fx)+d*fx)*fy);
       }
     }
   }
   return {w,h,pixels:out};
 }
 function gazePose(im,dx,dy,left,right){
   return blink(gaze(im,dx,dy,left,right),left,right,true);
 }
 function gazeFrame(dx,dy,left=0,right=0,opening=0){
   const im=gazePose(articulation(opening).image,dx,dy,left,right),encoded=png(im);
   if(decode(encoded).pixels.some((v,i)=>v!==im.pixels[i]))throw Error("gaze_png_roundtrip");
   return {image:im,png:encoded};
 }

 // Three enlarged original/candidate heads on a single review sheet.
 const scale=3,gap=12,sw=w*scale*3+gap*2,sh=h*scale,sheet=new Uint8Array(sw*sh*4);
 for(let i=0;i<sheet.length;i+=4){sheet[i]=39;sheet[i+1]=35;sheet[i+2]=46;sheet[i+3]=255}
 for(const [k,im] of [original,...output.map(v=>v.image)].entries()){for(let y=0;y<h*scale;y++)for(let x=0;x<w*scale;x++){const i=(Math.floor(y/scale)*w+Math.floor(x/scale))*4,j=(y*sw+k*(w*scale+gap)+x)*4,a=im.pixels[i+3]/255;for(let ch=0;ch<3;ch++)sheet[j+ch]=Math.round(im.pixels[i+ch]*a+sheet[j+ch]*(1-a))}}
 return {original,output,articulation,blink,blinkFrame,gaze,gazePose,gazeFrame,sheet:png({w:sw,h:sh,pixels:sheet}),underpaint:png({w,h,pixels:under})}
}
const repo = process.argv[2] || process.cwd();
const out = process.argv[3];
if (!out) throw Error('Usage: node register-mouth.cjs REPO_ROOT OUTPUT_DIR');
const sourceBytes = fs.readFileSync(path.join(repo, 'zoeos_ui/assets/zoe-v510-primary.html'));
if (gitBlob(sourceBytes) !== '528cd72ba6861393a5bfdb35fde696a5e3fce2e1') throw Error('canonical head source blob mismatch');
const source = sourceBytes.toString('utf8');
const row = source.split('\n').find(l => l.startsWith('const layers='));
const layer = JSON.parse(row.slice(13,row.lastIndexOf(']')+1))[1];
if(layer.name !== "Head · original neutral with jaw mask" || layer.w !== 136 || layer.h !== 147) throw Error('unexpected head');
const candidates = [{"name":"parted-variant-b","path":"zoeos_ui/assets/live2d/zoe/facial-cleanup/cleaned/zoeos-facial-mouth-parted-variant-b.png","sha":"90ad07e0d5c2ff230b7d884ed10cc7afed03559d"},{"name":"parted-teeth","path":"zoeos_ui/assets/live2d/zoe/facial-cleanup/cleaned/zoeos-facial-mouth-parted-teeth.png","sha":"3a2c57ce3a96565f5b2555f2a0387e6482b85212"}].map(v=>{const bytes=fs.readFileSync(path.join(repo,v.path));if(gitBlob(bytes)!==v.sha)throw Error('mouth source blob mismatch: '+v.name);return {...v,data:bytes.toString('base64')};});
const gazeReview = process.argv[4] === '--gaze';
const refineLids = gazeReview || process.argv[4] === '--blink-refined';
const blinkReview = refineLids || process.argv[4] === '--blink';
const articulate = process.argv[4] === '--articulate';
const refined = blinkReview || articulate || process.argv[4] === '--refine';
if (process.argv[4] && !refined) throw Error('unknown option');
const result = registration(layer.data,candidates,refined);
fs.mkdirSync(out,{recursive:true});
for(const v of result.output) fs.writeFileSync(path.join(out,v.name+'.png'),Buffer.from(v.png,'base64'));
fs.writeFileSync(path.join(out,'mouth-underpaint.png'),Buffer.from(result.underpaint,'base64'));
fs.writeFileSync(path.join(out,'review.png'),Buffer.from(result.sheet,'base64'));
if (articulate) {
  const frames = Array.from({length:21},(_,i)=>result.articulation(i/20));
  for (const [i,f] of frames.entries()) fs.writeFileSync(path.join(out,'mouth-'+String(i).padStart(2,'0')+'.png'),Buffer.from(f.png,'base64'));
  fs.writeFileSync(path.join(out,'articulation.json'),JSON.stringify(frames.map(({png,image,...row})=>row),null,2));
}
if(gazeReview){
  for(const y of [-1,0,1])for(const x of [-1,0,1]){
    const frame=result.gazeFrame(x,y,0,0,.5);
    fs.writeFileSync(path.join(out,'gaze-'+(x+1)+'-'+(y+1)+'.png'),Buffer.from(frame.png,'base64'));
  }
}
if(blinkReview&&!gazeReview){
  for(let l=0;l<=4;l++)for(let r=0;r<=4;r++){
    const frame=result.blinkFrame(l/4,r/4,.5,refineLids);
    fs.writeFileSync(path.join(out,'blink-'+l+'-'+r+'.png'),Buffer.from(frame.png,'base64'));
  }
}
console.log(JSON.stringify(result.output.map(({png,image,...row})=>row),null,2));
