'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const REQUIRED_HASHES = Object.freeze([
  "Zoe_Rig_v12.93.html",
  "Candidates/Zoe_Rig_v13.42_Consolidated.html",
  "Candidates/Zoe_Rig_v13.4_UpperBody.html",
  "Candidates/ZoeStyles_Review.html",
  "Candidates/Zoe_Rig_Combined_Surface_Candidate.html"
]);
function verifyAssets(manifest, read, digest) {
  if (manifest?.schemaVersion !== 1 || manifest.package !== 'ZoeRig' || !Array.isArray(manifest.assets)) throw Error('Invalid ZoeRig manifest');
  const entries = new Map();
  for (const a of manifest.assets) {
    if (typeof a?.path !== 'string' || !a.path.split('/').every(p => /^[A-Za-z0-9_.-]+$/.test(p) && p !== '.' && p !== '..')) throw Error('Invalid asset path');
    if (entries.has(a.path)) throw Error('Duplicate asset: ' + a.path);
    if (a.sha256 !== undefined && !/^[0-9a-f]{64}$/.test(a.sha256)) throw Error('Invalid checksum: ' + a.path);
    entries.set(a.path, a);
  }
  for (const p of REQUIRED_HASHES) if (!entries.get(p)?.sha256) throw Error('Missing required checksum: ' + p);
  const checked = [];
  for (const [p,a] of entries) {
    const bytes = read(p);
    if (a.sha256 && digest(bytes) !== a.sha256) throw Error('Checksum mismatch: ' + p);
    checked.push({path:p, hashed:!!a.sha256});
  }
  return checked;
}
module.exports = {verifyAssets, REQUIRED_HASHES};
if (require.main === module) {
  const root = path.resolve(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/');
  try {
    const manifest = JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
    const results = verifyAssets(manifest,p=>fs.readFileSync(path.join(root,p)),b=>crypto.createHash('sha256').update(b).digest('hex'));
    for (const r of results) console.log((r.hashed?'SHA256 OK: ':'Exists: ')+r.path);
  } catch (e) { console.error(e.message); process.exitCode=1; }
}
