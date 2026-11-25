'use strict';
// Read-only planar knee audit for the v5.10 canvas. Does not alter the renderer.
const point = p => p && Number.isFinite(p.x) && Number.isFinite(p.y);
const sub = (a,b) => ({x:a.x-b.x,y:a.y-b.y});
const cross = (a,b) => a.x*b.y-a.y*b.x;
const length = p => Math.hypot(p.x,p.y);
const rotate = (p,a) => ({x:p.x*Math.cos(a)-p.y*Math.sin(a),y:p.x*Math.sin(a)+p.y*Math.cos(a)});
function branch(hip,knee,ankle,epsilon=1e-6) {
  if (![hip,knee,ankle].every(point) || !Number.isFinite(epsilon) || epsilon<=0 || epsilon>=1) throw Error('invalid geometry');
  const a=sub(ankle,hip), b=sub(knee,hip), scale=length(a)*length(b);
  if (!Number.isFinite(scale) || scale===0) return null;
  const s=cross(a,b)/scale;
  return Math.abs(s)<=epsilon ? null : Math.sign(s);
}
function reference(anchors,hipDegrees,kneeDegrees) {
  if (!anchors || ![anchors.hip,anchors.knee,anchors.ankle].every(point) || !Number.isFinite(hipDegrees) || !Number.isFinite(kneeDegrees)) throw Error('invalid reference');
  const h=anchors.hip, u=sub(anchors.knee,h), l=sub(anchors.ankle,anchors.knee);
  if (!length(u)||!length(l)) throw Error('zero-length bone');
  const a=hipDegrees*Math.PI/180,b=kneeDegrees*Math.PI/180;
  const upper=rotate(u,a), lower=rotate(l,a+b);
  const knee={x:h.x+upper.x,y:h.y+upper.y};
  const ankle={x:knee.x+lower.x,y:knee.y+lower.y};
  return {hip:h,knee,ankle,sign:branch(h,knee,ankle)};
}
function audit(anchors,rendered,expectedSign,tolerance=0.5) {
  if (!anchors || !rendered || ![anchors.hip,anchors.knee,anchors.ankle,rendered.hip,rendered.knee,rendered.ankle].every(point) || ![null,-1,1].includes(expectedSign) || !Number.isFinite(tolerance) || tolerance<0) throw Error('invalid audit input');
  const thigh=length(sub(anchors.knee,anchors.hip)),shin=length(sub(anchors.ankle,anchors.knee));
  if (!thigh||!shin) throw Error('zero-length bone');
  const thighError=Math.abs(length(sub(rendered.knee,rendered.hip))-thigh);
  const shinError=Math.abs(length(sub(rendered.ankle,rendered.knee))-shin);
  const sign=branch(rendered.hip,rendered.knee,rendered.ankle);
  const direction=expectedSign===null||sign===null?'indeterminate':sign===expectedSign?'match':'reversed';
  return {direction,sign,thighError,shinError,lengthsPreserved:thighError<=tolerance&&shinError<=tolerance};
}
module.exports={branch,reference,audit};
