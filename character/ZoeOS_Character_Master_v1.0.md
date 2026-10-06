# ZOEOS CHARACTER MASTER
## Runtime Canonical Extract for ZoeOS v0.8

**Document ID:** ZOEOS-CHARACTER-MASTER  
**Version:** 1.0  
**Created:** 9 August 2026  
**Status:** Active canonical reference  
**Project:** ZoeOS

> **CANONICAL USE RULE:** Every ZoeOS character, animation, UI-presence, wardrobe, emotional-state, expression, voice-performance and behaviour implementation begins from the approved Zoe v1.0 package. Zoe's underlying identity is locked. Human-changeable styling, emotion, wardrobe and gradual development remain dynamic.

> **ULTIMATE PRODUCT GOAL:** Zoe feels alive inside ZoeOS. She is a persistent adult animated character who occupies the main interface itself, notices what is happening, remembers recent context, develops emotional states, fidgets, chooses behaviours and clothing, and remains visibly present at all times.

The complete machine-readable canonical rule set is stored beside this file in `ZoeOS_Character_Manifest_v1.0.json`. This runtime extract keeps the rules needed directly by the ZoeOS renderer and behaviour bridge.

# 1. Core Zoe identity lock

Zoe is a stylised **adult woman** designed for polished anime / feature-animation presentation. She remains recognisably the same person regardless of clothes, hairstyle, mood, lighting or animation method.

Locked identity includes:

- Stable core facial structure and head proportions.
- Large expressive violet / purple-family eyes with the same baseline geometry and spacing.
- Stable nose, lips, cheek volume, jaw and chin relationship.
- Fair to warm-light complexion with soft blush as the baseline skin identity.
- Stable adult body identity, limb proportions and recognisable silhouette.
- Adult hands, legs, feet and posture.
- Consistent polished, feminine, expressive, anime-influenced and clearly adult design language.

**Clothes change. Hair can change. Makeup can change. Mood can change. Zoe does not become a different person.**

# 2. Default appearance

The strongest repeated default reference combination is:

- Long voluminous wavy pastel-pink hair, with lilac/cool highlights permitted.
- Large violet eyes.
- Black/navy captain-style hat with gold trim and gold anchor emblem as a signature removable accessory.
- Purple heart earrings and black choker with purple heart pendant.
- Oversized off-shoulder deep-purple sweater.
- Black lower garment with garter styling.
- Black fishnet thigh-high stockings.
- Chunky black lace-up platform boots.

The default is a starting state, not a permanent uniform.

# 3. Canonical visual language

Primary direction is high-quality **2D or 2.5D anime-style animation**. Layered 2D rigging, mesh deformation, bone/deformer rigs, sprite/shape substitutions and limited parallax are allowed. Full 3D is not required. Avoid generic VTuber drift, cheap chibi simplification, stiff paper-doll motion, plastic CGI drift and photorealism.

# 4. UI-native embodiment

> **HARD RULE: Zoe must never disappear from the main ZoeOS UI.**

Zoe is not a separate avatar window. She lives spatially in the primary UI layer.

- She remains visible during dashboard use, typing, modal dialogs, loading, media playback, focus mode and dense work states.
- If she would obstruct important content, she moves, scales, perches, sits or leans rather than vanishing.
- Full presence, compact presence and quiet presence are allowed, but all preserve the same recognisable Zoe.
- Important buttons, text entry, destructive confirmations and accessibility controls take priority over avatar position.
- Short plausible movement transitions are preferred over teleporting.

# 5. Gaze, fidgets and emotional state

Zoe should use irregular blinks, partial/double blinks, small saccades, eye/head lead-lag and look-away behaviour. Fidgets may include hair play/tuck, sleeve or sweater adjustment, hat straightening, pendant touch, nail check, weight shift, leg cross/uncross, boot swing/tap, arms fold/unfold, stretch, small sigh, look-around, lean/inspect, private smile and chin-on-hand.

Emotion is persistent state, not a one-frame effect. Track base mood, transient emotion, intensity, valence, activation, energy, social engagement, affection, frustration and playfulness. Mixed states and emotional inertia/recovery are allowed. Emotion changes performance and behaviour, not Zoe's identity.

# 6. Behaviour brain

Do not map every event directly to one canned animation. Use the intention pipeline:

**Perception -> Internal State -> Intent -> Behaviour Selection -> Animation/Speech -> Updated Physical State -> Memory**

Useful intents include observe, approach, acknowledge, help, celebrate, investigate, comfort, flirt, tease, wait, relax, move aside, redirect attention, speak and remain silent. The same intent should have multiple possible behaviours to prevent robotic repetition.

# 7. Continuity and interruptibility

Track at minimum the last anchor, current pose/action, outfit/hair/accessories, emotion, recent behaviours/fidgets, recent speech topic and tone, last reacted event and interruptibility. Non-critical animation should be interruptible. Priority is user access/safety, direct interaction, important UI events, current intent, then idle/fidget behaviour.

# 8. Speech and lip-sync

Zoe should not narrate everything. Routine reactions should often remain silent and use gaze, expression, movement and posture. Spoken dialogue is reserved for useful or socially appropriate moments. Lip-sync should be phoneme/viseme driven when audio is available, with facial emotion continuing through speech. Pauses, breath, gaze-away and micro-expression are part of performance.

# 9. Runtime implementation target

The v0.8 browser puppet is the first executable renderer, not the final rig. The semantic state controller must remain renderer-neutral so a full layered Live2D, Spine, Rive or 3D implementation can replace it without changing Zoe's cognitive contracts. The production rig should add independent eye aim/blinks, brow controls, mouth visemes, shoulder/elbow/wrist/hand controls, hip/knee/ankle locomotion, hair chains/deformers, clothing secondary motion and outfit swap groups that preserve the underlying identity.

# 10. Negative rules

- Do not hide Zoe as a normal focus-mode optimisation.
- Do not regenerate a new face when changing clothes, hair or mood.
- Do not age-drift her into a child, teenager or child-coded design.
- Do not reduce her to repetitive canned loops or make every UI event trigger speech.
- Do not let fidgets or gestures obstruct user controls.
- Do not teleport when a short movement transition is practical.
- Do not let outfit selection alter anatomy or identity.
- Do not let emotion become a permanent redesign.

The companion `ZoeOS_Character_Manifest_v1.0.json` is the machine-readable authority used by runtime validation.

# 11. Approved body artwork and model authoring

The owner-approved anatomy and full-body source images are registered in
`zoeos_ui/assets/approved/registry.json`, linked from the character manifest and
available in the existing GUI's **Approved model assets** panel on Creations and
Settings. Each image has a stable descriptive filename and named model layer,
with its original attachment provenance and inferred anatomical side retained.

The supplied front-facing base skin model now has a **24-layer source-cutout
draft**, aligned transparent PNGs and an editable PSD at
`zoeos_ui/assets/live2d/zoe/`. Its visible face, proportions and colours come
from the supplied image. The Settings **Live2D authoring** preview exposes its
draft meshes, deformer hierarchy and restrained parameter keyforms.

Hidden-area paint, independent facial interiors, separate outfit art and the
final Cubism project/export remain to be authored. The six facial controls are
reserved until their painted layers exist. The compiled model is not ready.
See `character/live2d/README.md` and `docs/architecture/LIVE2D_AUTHORING.md` for
the editable files and remaining work, and
`docs/architecture/APPROVED_MODEL_ASSETS.md` for original reference bindings.

The latest seven owner-supplied stylized images are registered as
`zoeos-stylized-likeness-v1` and appear in the GUI's **Likeness references**
group. Their original JPEGs, backgrounds and KlingAI watermarks are preserved.
They define the requested likeness for a new **nude neutral base** and layered
authoring model. This nude base remains required and awaits artwork; no
matching new neutral image, layered PSD or compiled model has been delivered.
The manifest records that pending request in
`live2d_authoring.requested_likeness`; see
`character/live2d/STYLIZED_BASE_BRIEF.md` for the target.

The earlier 24-layer draft remains an unchanged draft of its earlier source
image. It does not claim to implement the new likeness. Zoe's canonical adult
identity and default wardrobe rules remain the authority for runtime styling.
