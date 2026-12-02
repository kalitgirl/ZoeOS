# RC92 — canonical facial integration readiness audit

Audited actual source and asset manifests at commit 7d6bfc16ebd396472100892e2312877e1414928a.
No replacement artwork, renderer activation, or calibration is claimed.

## Renderer boundary

- Primary v5.10 uses the existing signed 700 × 1000 source HTML
  (`528cd72ba6861393a5bfdb35fde696a5e3fce2e1` Git blob). Its pose receiver accepts eight limb
  joints. `drawExpressionOverlay` and `drawEyelidGuides` draw
  diagnostic strokes/ellipses rather than isolated painted facial features.
  Do not route RC91 mouth cues to those guides: the original mouth would
  remain visible beneath the overlay.
- Earlier Live2D authoring (`75db781ea7619edabb27ede3833ad6a66996344f`) has
  ParamMouthOpenY at 0 and 1 with zero effects, requires_paint.
  Core preview (`46b21fd316ec44ae68c6eb151bf5712ba513893b`) explicitly rejects facial parameters.
  Keep that allowlist intact.
- The facial cleanup package is a source preparation package, not a
  registered rig. Its bundle reports activation_ready=false.
  The manifest lists six head pixel layers, but their presence in
  a manifest does not prove pixel registration with v5.10.

## Existing mouth assets — registration work queue

Read the actual cleanup report and compare its source/cleaned SHA-256
strings with the approved registry and cleanup bundle manifest:
15 mouth entries, 13 not reported canvas-clipped,
0 aligned and 0 runtime-ready.
15/15 cleaned digest strings agree with
the bundle; 15/15 source digest strings
agree with the registry. This compares metadata only; no new PNG byte
verification or visual inspection was performed.

| Asset suffix | Source bbox (x0,y0,x1,y1) | Canvas clipping |
|---|---|---|
| closed-variant-a | 0, 225, 1280, 816 | Clipped — exclude from initial speech set |
| closed-variant-b | 57, 274, 1162, 752 | Not reported clipped |
| closed-variant-c | 104, 223, 1251, 827 | Not reported clipped |
| closed-variant-d | 264, 306, 991, 759 | Not reported clipped |
| closed-variant-e | 238, 256, 1076, 723 | Not reported clipped |
| closed-variant-f | 158, 246, 1064, 640 | Not reported clipped |
| open-tongue-extended-variant-a | 445, 219, 866, 743 | Not reported clipped |
| open-tongue-extended-variant-b | 138, 31, 1092, 934 | Not reported clipped |
| open-tongue-extended-variant-c | 238, 46, 1102, 919 | Not reported clipped |
| open-tongue-extended-with-edge-content | 158, 16, 980, 936 | Not reported clipped |
| open-tongue-visible | 169, 133, 1195, 838 | Not reported clipped |
| parted-teeth | 142, 106, 1193, 620 | Not reported clipped |
| parted-variant-b | 346, 374, 1117, 804 | Not reported clipped |
| smile-open-teeth | 0, 59, 1192, 920 | Clipped — exclude from initial speech set |
| smile-teeth-closed | 78, 29, 1253, 893 | Not reported clipped |

These are source-space bounds, NOT target mouth positions. Do not scale
or place the isolated mouth variants solely by their bounding boxes.
Initial candidates: preserve the exact neutral closed-mouth layer
from the existing layered head; inspect the two non-clipped parted
variants for a modest opening; inspect the tongue-visible variant
for wider articulation only after verifying likeness. Extended-tongue
and smile variants are not neutral speech substitutes. Selection is
provisional until the actual pixels and mouth corners are examined.

## Acceptance sequence

1. Obtain the latest canonical ZoeRig head and source-layer geometry,
   including the exact neutral mouth, head underpaint, independent eyes
   and lashes. Verify asset bytes against their manifest and confirm
   the head matches the running rig, rather than the earlier draft.
2. Register corner landmarks, lip centreline, upper/lower contours and
   head-local coordinates; preserve visible artwork outside the mouth
   mask. Verify closed neutral recomposition matches original pixels.
3. Author a genuine mouth-only open/close deformation with intermediate
   keyforms, underpaint and interior occlusion. Verify closed, halfway,
   wide-open and return-to-neutral; ensure no duplicate mouth or seam.
4. Test independent left/right blinks and expression combinations at
   every mouth opening; inspect eyelash visibility, not just flags.
5. Subscribe the validated renderer to RC91 media-time events only
   after these checks. Verify real audio playback, seeking, buffering,
   replacement and cancellation using the exact approved head.
   Keep production and experimental 3D assets separate.

Blocker: current renderer cannot safely animate these parts yet.
The manifest resolved the report to head-layers/run-report.json
(Git blob e7b16d0469287d57e3ee839cf69644c3ad5b9baf); the older README
filename returned 404. Its historical results report zero changed RGBA
pixels in neutral recomposition, including independently decoded PSD
layers, with the original nose contour unchanged. Mouth_Closed has
source bounds [724,651,961,794] and source mask ellipse [842,722,111,64].
The report explicitly marks full_body_alignment_verified=false,
facial_keyforms_authored=false and activation_ready=false. These are
historical report results, not freshly rerun pixel tests. No file bytes were changed in this audit. No tests of
actual deformation or lip-sync were executed. No paid tools or merge.
