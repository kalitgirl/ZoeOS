# Zoe Rig v5.10.00 — pose difference heatmap

This owner-provided checkpoint adds an experimental comparison of neutral and stride-pose pixels, a decoded-sprite report, and optional PNG heatmap export. It is **not** a deformation repair or approved production avatar.

## Pinned inputs and art integrity

- Original archive SHA-256: `ecf98e9be629eb5ab0cbbc475a5028ffb2f8cc866c72a3980106fdc5d734da5a`
- Original v5.10 HTML SHA-256: `6fda26d78906d0705f4b6ea08d640cf65753a82200f736785f3d323e6b6777e5`
- 17 embedded sprite PNGs match the v5.00.00 embedded sprites byte-for-byte by decoded PNG SHA-256.
- Unmodified upstream checkpoint contains the same `angles[key]` JavaScript error as v5.00.00. The importer applies the single `vals[key]` correction after validating all original bytes; the expected repaired HTML SHA-256 is pinned.

## Stage and inspect

```sh
python scripts/import_zoe_rig_v510.py /path/to/Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip --verify-only
python scripts/import_zoe_rig_v510.py /path/to/Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip
python run_zoeos.py
```

Open `http://127.0.0.1:8765/web/zoe-rig-v510-diagnostics.html`; the page checks a versioned manifest and opens an isolated, sandboxed iframe if the v5.10 preview was actually staged. Use the original preview's v5.10 comparison button and PNG export. A missing manifest reports an explicit blocker rather than implying successful import.

The raw ZIP is retained in the owner's files; it is not committed by this PR. If reimporting, remove the experimental v5.10 staging directory explicitly after backing up any changes; the importer refuses accidental overwrites.

**Scope:** The program verifies file identity, 17 source sprites and importer mechanics. Only a real visual review can judge silhouette, concealed joints, seamless skin, pose quality, eye tracking, head turning and foot contact. Heatmap activity does not independently prove correct animation, and the v5.10 package still is not a Cubism MOC3/model3 model. The main ZoeOS character, canonical identity and voice remain unchanged. Use the separate v5.00 experimental motion bridge for live ZoeOS-state comparison once its PR is ready.
