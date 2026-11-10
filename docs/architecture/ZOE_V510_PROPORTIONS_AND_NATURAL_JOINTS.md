# Zoe v5.10 — canonical visual proportions and natural joint continuity

## Original references recovered and verified

The original owner-supplied **Zoe Live2D Character Reference Sheet.png** has been recovered from the user's file Library (SHA-256 `881b1146df7da14e44ba88164657501f64a1cf5f2aa544f10f4eb3aabaeda94a`). It includes six clothed front/three-quarter/side/back views, unclothed base rigging turnaround, facial expression/part breakdown, hands/feet, and a stated **5′10″ (178 cm)** character height. The additional **Stylised Character Reference Sheet.png** (SHA-256 `8d1f7350b66106b3c86060be0b173e79acec45314bc9be112c53f429213fe27c`) supplies body turnarounds, head angles, walking/running, seated poses, hand gestures and foot-angle examples.

**Policy:** These are Zoe's design references, not a license to change her underlying identity. Her recognisable face, natural eye colour, body proportions and immutable physical features are locked; hairstyle, styling and removable clothes stay changeable. Keep body, clothing and hair in separate editable layers. Never swap her underlying artwork to an unrelated human figure. Original image bytes remain in owner Library; this PR does not commit private reference images into the public repo.

## Source rig to compare, not a silently revised character

The installed `zoe-v510-primary.html` contains 17 aligned 700 × 1000 PNG source layers from `Zoe_Base_2D_Rig`, pinned by its SHA-256 loader. The published `layer_manifest.json` estimates joint anchors in source canvas pixels (not final anatomical certification):

| Region | Current source pivot positions | Immediate joint-quality concern |
|---|---|---|
| Neck / head | neck (350, 230), head centre ≈(350,150) | Continuous neck, proper **head rotation**, independently tracking eyes (not stretched neck) |
| Shoulders | L (270,255), R (430,255) | Arms blend into shoulder caps without exposed circular seams |
| Elbows | L (248,385), R (452,385) | Upper/forearm shaded join, bends without detached skin |
| Wrists | L (236,505), R (464,505) | Hand roots remain flush to forearms while pointing, waving and gesturing |
| Hips | L (300,479), R (400,479) | Thigh roots overlap pelvis while moving; no abrupt short-cut edge |
| Knees | L (302,695), R (398,695) | Reduce clearly circular hinge artefacts; preserve natural flex and volume |
| Ankles | L (300,898), R (400,898) | Calves/feet join continuously during swing and heel/toe contact |

Reference-based checks must review **the whole character**, including hair length, head-to-body ratio, bust/waist, pelvis width, thighs, calf taper, arm length, hands and feet, from front/side/three-quarter/back views. The current source provides predominantly *front-view sprites*; a single 2D front rig cannot genuinely certify all turnaround proportions. Do not infer numeric proportions from an uncalibrated collage or silently rescale the locked body to fit a guess.

## Implemented correction: reversible 13-pivot skin-continuity pass

`zoe-v510-anatomical-joints.js` attaches only after checksum verification inside the existing `sandbox="allow-scripts"` v5.10 avatar. It runs immediately after the normal source `draw()`. It transforms both knees, ankles, elbows, wrists, shoulders and hips with the current parent-bone angles and root-offset, plus a neck patch. A narrow skin-colour-and-alpha-gated elliptical blur softens obvious circular joint shading while preserving outer transparency and facial/hair pixels. The original source art PNGs, face, body proportions, and motion/world foot controllers are **not replaced**. A reversible runtime toggle is available for before/after measurement and emergency disable; any unsupported browser drawing capability is a safe no-op.

In a local Chromium review, source art decoded and the same rest and bent poses were rendered with correction on/off; **13 joint locations** were tracked and the face stayed outside the edited patches. The correction pass added approximately **3.6 ms per frame** on that test machine, but the legacy source rendering itself took approximately 162 ms/frame: this is a warning for real-world performance, not a device benchmark. No claim of smooth animation at 60 FPS.

**Not yet repaired:** source-mesh triangle edges, truly detached wrist/ankle seams in extreme poses, long-hair physics, full multi-angle geometry or anatomical two-bone skinning. Softening existing pixels cannot fill missing artwork or change skeleton topology. Later source-art repaints, calibrated overlap/pivot moves and side/back body meshes will be necessary before claiming completion.

## Verification gates

1. Unit tests: 13 finite pivots, rest coordinates, motion-following elbow/knee/wrist/ankle positions, no invalid pose/canvas changes.
2. Actual Chromium in-source screenshot: knee pixels differ when enabled; face pixels remain byte-identical; old v5.10 source SHA stays unchanged.
3. Existing primary-avatar start/recovery, ZoeOS motion, SurfaceCorrect and original-archive integrity CI must pass before merge.
4. Follow-up: hand/ankle connector artwork repair and side/back proportion sheet alignment (do not hide gaps with blur). Recheck joints at 0°, 20°, 40° and ~60° bend in multiple body views.
