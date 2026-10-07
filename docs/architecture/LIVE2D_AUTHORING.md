# Zoe Live2D authoring

The layered authoring draft separates the owner's approved Zoe base skin model into
aligned transparent cuts and records draft meshes, deformers and controls in
`zoeos_ui/assets/live2d/zoe/authoring.json`. It supplies editable starting material for
Cubism authoring. A separate genuine Cubism draft export now preserves these
earlier source layers, as described in
[the export qualification](../../zoeos_ui/assets/live2d/zoe/export-draft/README.md).
A separately labeled GUI preview now renders that genuine export with local
official Core and three small authored breathing, head-dip and hair-sway clips.
See [draft playback](../../zoeos_ui/assets/live2d/zoe/draft-playback/README.md)
for setup and scope. Latest likeness, facial parts, concealed joint paint and
broad motion authoring remain unfinished. The latest model's readiness remains
pending.

## Sources and identity

`character/ZoeOS_Character_Master_v1.0.md` and its companion JSON are the
canonical identity authority. Preserve adult proportions, violet eye geometry,
face structure, complexion and silhouette. The default outfit remains the
deep-purple off-shoulder sweater, black lower garment, garters, fishnets and
platform lace-up boots, with captain hat, heart earrings and choker/pendant.
The supplied sheet's bra/garter/heeled-boot clothing is an alternate wardrobe
reference; it does not replace the canonical default.

The draft extracts the front figure from the owner-approved
`zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg`,
with crop `[215, 200, 450, 1024]` (`x, y, width, height`). It removes connected
black background into transparency and preserves the visible painted source
pixels, including the existing face, pink hair, bare body, earrings and choker.
The original JPEG remains unchanged. Zoe's core identity is not regenerated.

The authoring canvas is 450 × 1024. PNG layers are individually cropped, not
450 × 1024 files: their `bounds` are `[x, y, width, height]` within that shared
canvas. Place each PNG at its recorded origin; do not center each crop. The
24-layer `zoe-front-draft.psd` already holds the positions, while
`zoe-front-neutral.png` provides the full aligned neutral composite. Both are
under `zoeos_ui/assets/live2d/zoe/` with the JSON and `layers/` PNGs.

This is the undressed base-body authoring project. Separate outfit layers can
be built over it; the canonical default wardrobe remains the styling authority
for dressed runtime presentation. The base source has no hat, so the package
contains no `Hat_Captain` layer or hat parameter.

`zoeos_ui/assets/approved/zoeos-reference-live2d-character-sheet.jpg` and the
approved anatomy images are separate authoring references. Their drawings are
flattened onto opaque backgrounds. Descriptive filenames and named bindings
in the registry do not provide missing transparency, concealed surfaces or
Cubism geometry. Preserve the original reference files and their provenance.

## Authoring contract

The package's `authoring.json` records the shared canvas and, for each layer, `id`, `name`,
`url`, `part`, `draw_order`, `deformer_id`, `bounds`, `mesh` and source IDs.
Deformers have stable IDs, names, parents, types and pivots. Parameters record
their IDs, ranges, defaults, preview steps, semantic source path with scale and
offset, and keyform values with affine delta effects.

This is a **ZoeOS draft preview format**, not a Cubism import format. Its mesh
topology and affine deltas make the draft inspectable in ZoeOS; they do not
replace manually authored Cubism warp-deformer keyforms. Import an aligned
layered PSD into Cubism Editor, build the Cubism project, and save a `.cmo3`.
Do not rename the custom JSON or PSD to `.moc3` or `.model3.json`.

Layer names and side conventions remain stable through authoring. `Left` and
`Right` mean Zoe's anatomical sides; in the neutral front view her left is
viewer-right. Reference-view labels such as `profile-facing-left` describe
image direction only. Check each cropped limb against the full figure before
assigning its side; inferred anatomy reference metadata remains visible in
the approved registry.

## Layer cuts and draw order

The draft uses the following stable parts. Draw order is an independent
property from deformer parenting: a hair lock can follow the head while
rendering behind the torso.

| Layer family | Authoring purpose | Neutral draw relationship |
| --- | --- | --- |
| `Hair_Back_Left`, `Hair_Back_Right` | Rear hair masses | Behind body and limbs |
| `Leg_Left_Thigh/Shin/Foot`, `Leg_Right_Thigh/Shin/Foot` | Two bare leg chains | Behind pelvis; initial exclusive cuts have no painted joint overlaps |
| `Body_Pelvis`, `Body_Torso` | Bare pelvis and torso cuts | Above leg roots; initial exclusive cuts need concealed overlap paint |
| `Arm_Left_Upper/Fore`, `Arm_Right_Upper/Fore`, `Hand_Left`, `Hand_Right` | Bare shoulder, elbow and wrist chains | Follow the source and manifest order; reserve motion-dependent draw swaps for crossing gestures |
| `Neck_Accessories` | Neck/choker/pendant draft cut | Above torso, below chin and overlying hair |
| `Face_Base` | Face support beneath feature cuts | Below eyes, brows, mouth and fringe |
| `Eye_Left`, `Eye_Right`, `Brow_Left`, `Brow_Right`, `Mouth_Base` | Draft feature regions | Above face, below foreground hair |
| `Hair_Front` | Foreground/fringe hair mass | Above face and shoulder areas it covers |

Use the numeric `draw_order` in the package as the starting order. In Cubism,
give siblings enough spacing to insert new meshes. Exclusive pixel masks
partition the neutral source; they do not create hidden overlaps. Compare the neutral
composite to the source before adding motion. When authoring a crossed arm or
a hand-to-face pose, move its authored garment and hand together through draw
order keyforms once separate garment art exists.

The following is a repaint/subdivision checklist, not a list of implemented
parts. The cutout draft needs this additional art before production:

The owner has since supplied 38 facial images across batches 5–8, registered
as 29 unique originals: 15 mouth states, six closed eyelids, two iris images,
four open eyes, one combined brow image and one face with painted features.
They are in the GUI's **Facial parts** group and the canonical manifest's
`live2d_authoring.facial_source_parts`. Use this painted source material for
feature authoring and review placement against the selected face. The originals
remain opaque, differently scaled state images rather than aligned model
layers. The supplied face includes eyes, brows, nose and lips; it is not blank
under-feature paint. The existing draft face cutout has holes beneath extracted
features, so it still needs underlying face coverage.

Selecting a supplied mouth opens `Mouth_Base` in the inspector; other facial
sources open `Face_Base` because anatomical eye sides are unverified. These
selections change only the inspected part. The earlier 24 layers, compiled
export and parameter values are unchanged, and six continuous facial controls
stay disabled pending independent layers, clipping and keyforms.

- Split each eye into sclera, iris/pupil, highlights, upper/lower lids and
  lashes, plus a closed-lid line. Clip iris/pupil/highlights to the eye opening.
  A compressed whole-eye crop is not an authored blink or gaze mechanism.
- Split `Mouth_Base` into cavity, upper/lower teeth, tongue and upper/lower
  lips, using the supplied mouth states where they match the chosen face.
  Author neutral closed, open, rounded and smile shapes with concealed
  interiors. Scaling a lip crop does not create a mouth interior.
- Separate ears, neck, choker, pendant and earrings as needed
  for independent secondary motion. Divide hair masses into root/mid/tip
  chains and paint the scalp/rear surfaces revealed by movement.
- Paint hidden shoulder, elbow, wrist, hip, knee, ankle and neckline overlaps.
  A source image only contains surfaces visible in its original pose.
- Author the sweater body/collar/hem, sleeve sections/cuffs, lower garment,
  garters, stocking sections, boot shafts/feet and removable captain hat as
  independent outfit layers over the base body before implementing wardrobe
  swaps. Add authored hand shapes
  for relaxed, open, pointing, fist and required fidgets.

## Cubism deformer hierarchy

Use stable deformer IDs from `authoring.json` for the initial import. The draft
contains `Root → Pelvis → Torso → Chest → Neck → Head`, with per-side
shoulder/elbow/wrist and hip/knee/ankle chains, plus local face/hair controls.
Build the following expanded relationships as the geometry becomes more detailed. Rotation
deformers use the anatomical joint pivot; warp deformers shape the surface.

```text
Root transform
└── Body position / pelvis warp
    ├── Left hip rotation → thigh warp → knee rotation
    │   └── shin warp → ankle rotation → foot warp
    ├── Right hip rotation → thigh warp → knee rotation
    │   └── shin warp → ankle rotation → foot warp
    └── Torso lean warp → chest / breath warp
        ├── Left shoulder rotation → upper-arm warp → elbow rotation
        │   └── forearm warp → wrist rotation → hand warp / pose parts
        ├── Right shoulder rotation → upper-arm warp → elbow rotation
        │   └── forearm warp → wrist rotation → hand warp / pose parts
        ├── Pendant secondary-motion deformer
        └── Neck warp → head XY warp → head Z rotation
            ├── Face support and local eye / brow / mouth warps
            ├── Earring and future removable-hat secondary-motion deformers
            └── Front / side / back hair root → mid → tip chains
```

When outfit art is added, keep matching sleeves under the arm chain, stockings
under the leg chain and boots under the ankle/foot chain. Outfit swaps inherit the existing anatomy
rather than modifying body proportions. Back hair remains attached to the
head; body motion can drive its physics without reparenting it to the pelvis.
Use independent local feature warps so blinking and speech can continue while
the head moves.

## Parameters and keyforms

The package's parameter records are the exact draft preview contract. Use
standard Cubism IDs for shared head/body/eye/mouth controls and separate custom
`ParamZoe...` controls for limbs and hair. Head, body, limb and hair controls
apply draft affine effects. The eye-open, eye-aim and mouth controls have
`preview_support: requires_paint` and empty effect lists; those IDs reserve
the eventual Cubism contract without claiming completed blinks, gaze or speech.

The ranges below match the draft; the suggested expanded keyforms describe
remaining Cubism authoring. Widen ranges only after painting and testing the
required surfaces.

| Controls | Draft range and keyforms | Remaining Cubism authoring work |
| --- | --- | --- |
| `ParamAngleX/Y/Z` | X: -12/0/12; Y and Z: -8/0/8 | Author XY combinations with perspective, ears, face contour and hair reveals; Z rotates around neck attachment |
| `ParamBodyAngleX/Y/Z` | X: -6/0/6; Y: -4/0/4; Z: -5/0/5 | Shape torso/shoulder/pelvis motion; avoid stretching the face through body transforms |
| `ParamBreath` | 0 and 1; neutral 0 | Add midpoint and subtle chest expansion with shoulder response and stable planted feet |
| `ParamZoeBodyBob`, `ParamZoeBodySway` | -1/0/1 | Coordinate body translation with validated foot contacts |
| `ParamEyeLOpen`, `ParamEyeROpen` | Reserved 0 and 1; neutral 1; no effects | Add midpoint and independent lid closure; preserve iris coverage and closed line at every gaze/head combination |
| `ParamEyeBallX/Y` | Reserved -1/0/1; no effects | Move clipped iris/pupil/highlights in both eyes; verify all nine XY gaze combinations |
| `ParamMouthOpenY` | Reserved 0 and 1; neutral 0; no effects | Add midpoint and closed-to-open cavity/lip deformation with teeth/tongue reveal |
| `ParamMouthForm` | Reserved -1/0/1; no effects | Concern/neutral/smile form; combine each with open values instead of a single speech shape |
| `ParamZoeArmLShoulder/RShoulder` | -10/0/10 | Rotate shoulder joints and repair contour/overlap keyforms |
| `ParamZoeArmLElbow/RElbow` | 0 and 18 | Add midpoint and painted elbow bend |
| `ParamZoeHandLAngle/RAngle` | -8/0/8 | Repair wrist overlap and hand shapes |
| `ParamZoeLegLHip/RHip` | -7/0/7 | Preserve segment length and pelvis overlap |
| `ParamZoeLegLKnee/RKnee` | 0 and 12 | Add midpoint and painted knee bend |
| `ParamZoeFootLAngle/RAngle` | -7/0/7 | Repair ankle overlap and validate foot contact |
| `ParamZoeHairL/R`, `ParamZoeHairFront` | -1/0/1 | Small secondary-motion offsets; subdivide and paint more locks before large swings |

For conservative first-pass controls, small head angles (roughly 8–12 degrees),
body angles (4–6 degrees), shoulder swing (10 degrees), elbow bend (18 degrees),
hip swing (7 degrees) and knee bend (12 degrees) keep cutout tests near their
source pose. Affine motion can still expose gaps inside these ranges; review
actual rendered extrema and reduce controls until overlap paint is complete.
Large turns, seated knees, crossing legs, folded arms and hand-to-face fidgets
require additional painted views/shapes and authored keyforms.

Author neutral shapes first, then each control's extremes, then combined
extremes. A 3 × 3 head XY grid, 3 × 3 gaze grid and mouth-open × mouth-form grid
are useful inspection sets; repair combinations where the single-axis shapes
produce collisions or missing surfaces. Keep eye openness and speech controls
independent of emotional brow and mouth-form controls.

Once the eye/brow art exists, add standard smile and brow controls as needed
(`ParamEyeLSmile/ParamEyeRSmile`, `ParamBrowLY/RY`, `ParamBrowLAngle/RAngle`).
Once mouth interiors exist, add an optional rounded-mouth control for visemes.
Map phonemes to tested mouth combinations; amplitude alone is a draft opening
signal, not a full viseme rig. Use explicit part groups and Cubism pose/opacity
for discrete hand shapes and outfits so interpolation does not accidentally
blend several variants. Outfit selection must keep the same body identity.

Hair, earrings, pendant and sweater hem/cuffs can receive physics only after
their deformation limits have been tested. Keep secondary motion subtle and
ensure direct manipulation, reduced motion and interruption can suppress it.

## Finishing and export

1. Open the aligned PSD in Cubism Editor, retain semantic names, create
   ArtMeshes and clipping masks, and replace draft topology where its uniform
   mesh is insufficient around lips, lids, fingers and silhouette bends.
2. Create the deformer hierarchy, set joint pivots and neutral pose, and author
   the standard/custom parameter keyforms. Check anatomical side assignments.
3. Paint missing overlaps, split facial and wardrobe parts, then validate all
   supported combined control extremes at the intended screen sizes. Test
   blinks during gaze/head motion, speech during emotion, foot contacts,
   garment seams, draw-order swaps and interrupted gestures.
4. Save the Cubism `.cmo3` project and export `.moc3`, `.model3.json`, texture
   atlases and any `.physics3.json`, `.pose3.json`, expression and motion files.
   The runtime should resolve every model path and registered parameter ID.
5. Bind exported parameter IDs to ZoeOS semantic motion, gait, attention,
   emotion and speech through a renderer adapter. Keep the persistent avatar
   visible during loading/failure and respect reduced motion. Mark compiled
   readiness only after that exported package loads and the integration checks
   pass; approved reference JPEGs keep their own source-only readiness.

The current authoring package supports review and continued art/rig work.
The GUI authoring panel's genuine Cubism preview plays three modest motions on
the earlier draft; it preserves the persistent painted avatar. Production
blink, mouth articulation, wardrobe swapping, latest-likeness playback and
broad poses require the remaining authoring and integration steps above.
The [runtime foundations](LIVE2D_RUNTIME_FOUNDATIONS.md) validate future imports,
sample authored curves and protect wardrobe transactions. Their motion sampler
is used by the draft preview; production import and wardrobe activation remain
pending.
