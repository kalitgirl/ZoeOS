# Zoe v5.10.00 — primary full-body avatar from owner artwork

## Main avatar selection

ZoeOS now **prefers the owner-supplied 17-layer v5.10.00 full-body renderer** instead of the legacy painted-turnaround avatar. The default bootstrap in `zoeos_ui/web/integrated-rig.js` loads `ZoeV510MainRenderer` from `zoeos_ui/web/zoe-v510-main-renderer.js` and, on successful first draw, marks the persistent avatar `data-rig="zoe-v510-main"`.

The new renderer uses the same `ZoeRoomMotion`, `ZoeGaitPose`, `ZoeMotionRig`, animation clock, presence layout, gestures and voice-attention signals. It does not introduce a competing autonomous avatar or voice controller. The canonical base art images are unchanged; styling is rendered in a removable, code-defined layer above the skin-only source. The initial outfit overlay is **provisional**, not final authored wardrobe art.

The older painted `character-renderer.js` and legacy `rig.js` are **retired from default selection**, retained exclusively as rollback/fallback. They are not deleted yet: successful visual validation and reliable fallback on an Intel Mac/browser are necessary before permanently removing that safety path. If the new source image fetch, decode, canvas or paint fails, ZoeOS falls back to the old renderer, and if that fails as well, uses its pre-existing static presence path.

## Source art committed to the private GitHub repository

`zoeos_ui/assets/zoe-v510/source/` contains **all 17 aligned 700×1000 transparent PNGs**, the owner's `layer_manifest.json`, the unmodified transparent composite and `render_bounds.json` used for efficient crops. These are real original image bytes, not placeholders.

`character/source_art/zoe-v510/archives/` contains:

- `Zoe_Base_2D_Rig.zip` preserved in six lossless byte chunks, including the original PSD, ORA and 134 source-part PNGs;
- `Zoe_Rig_Reference_Atlas_v1.zip` preserved in four lossless byte chunks, including the ten likeness/reference images and attachment guidance;
- `Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip` preserved as an intact, checksum-pinned original ZIP.

For transport limits the first two archives are stored as `.partNNN` Git blobs; all part SHA-256 and full ZIP SHA-256 values are pinned in `archives/manifest.json`. Reassemble the originals with:

```sh
python3 scripts/restore_zoe_v510_source_archives.py
```

The restorer refuses unexpected bytes or overwrites. Importer and CI integrity tests verify all 17 individual PNGs and byte-accurate restoration of all three archives.

## Deployment and privacy boundaries

The repository is **private**. Source PNGs under `zoeos_ui/assets/` will, however, be served as application assets if ZoeOS is deployed to a publicly accessible site. They are an unclothed authoring base, so do not deploy this branch to a public URL without confirming that exposure is intentional and reviewing asset-access controls. The in-app character is drawn with a provisional purple sweater, dark shorts, choker and captain-style hat.

No production website, running Intel Mac, or iPhone instance is claimed to have been remotely updated by merely merging a GitHub PR. Local ZoeOS installations must pull `main` or redeploy separately.

## Quality limitations and acceptance

The new source renderer is a **single front-view 2D layered model**, not a finished Cubism `.model3.json` / `.moc3` or a reconstructed full-turnaround model. It performs a two-bone planted-foot IK approximation based on the existing ZoeOS world-foot contact endpoints, which keeps sole targets in world space in numerical tests. In fully rendered extreme poses, knees and distal skin seams can still require manual correction. Natural head turns, independent eye tracking, final outfit layers, lip-sync deformations and true four-direction body appearance are **not yet delivered**.

Smoke tests include 17/17 image decode, neutral and walking canvas renders in Chromium, bounded world-foot anchoring, GitHub Python/Node code contracts and the existing app browser acceptance suite. Do not treat those as final appearance, gait, or device performance certification.

Rollback: revert the primary-selection PR or let the source load fail closed into the legacy painted renderer. The older portrait assets remain in repository history and are not removed from fallback.
