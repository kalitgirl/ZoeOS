# Zoe earlier draft playback

The GUI authoring panel can load the [qualified earlier Cubism draft](../export-draft/README.md)
with a separately installed official Cubism Core. Its WebGL preview renders
the genuine MOC3's 24 existing ArtMeshes and original textures. This is a
limited playback preview of the earlier source artwork. The persistent ZoeOS
avatar, voice and language remain unchanged.

`motions.json` pins three authored Motion3 clips to the existing authoring
source and compiled model:

| Clip | Duration | Controls and scope |
| --- | --- | --- |
| Draft breathing | 4 seconds, looping | Small chest-width change through `ParamBreath` |
| Draft head dip | 2 seconds, once | Small affine translation/tilt through `ParamAngleY` and `ParamAngleZ`; returns to neutral |
| Draft hair sway | 6 seconds, looping | Low-amplitude motion of the three existing hair sections |

The head dip does not supply perspective pitch. Hair sway uses authored
curves; it does not add physics or independently articulated strands. The
clips use existing active parameter IDs and remain inside their authored
ranges. Motion fade, pause, interruption and reset are handled by the preview
host. Hidden preview playback stops advancing, and reduced motion suppresses
animation.

## Install the local Core

1. Obtain the official Cubism SDK for Web/Core from
   [Live2D](https://www.live2d.com/en/sdk/download/web/), and read its applicable
   license terms. The official Core file is also published at
   <https://cubism.live2d.com/sdk-web/core/live2dcubismcore.min.js>.
2. From the ZoeOS repository root, copy the unchanged `live2dcubismcore.min.js`
   to `.zoeos_runtime/live2d/live2dcubismcore.min.js`. This private runtime
   directory is ignored by Git. Alternatively, set `ZOEOS_CUBISM_CORE_FILE` to
   the absolute path of the separately installed file before starting the
   ZoeOS server.
3. Open the existing Live2D authoring panel, start the Cubism draft preview,
   select a clip and use play, pause or reset.

The server accepts only the qualified Core 6.0.1 file: 228,042 bytes, SHA-256
`8741f739779b5d5210872bd3d7d99f0f1e56e6c87409e7d26d6bb4b80aa1ef47`.
`/api/live2d/core/status` reports its availability. The verified bytes are
served at `/runtime/live2d/live2dcubismcore.min.js`; a missing or mismatched
installation leaves the preview unavailable. ZoeOS does not bundle or
automatically download Core, a sample character, or third-party SDK renderer
code.

## Supported renderer and remaining work

The project-owned adapter checks MOC consistency and reads actual parameter,
part and drawable tables before rendering. It supports this draft's normal,
unmasked ArtMeshes and explicitly rejects unsupported masking, blend or
offscreen features. It is not a general Cubism SDK renderer.

The export qualification already records 24 drawables, 30 parameter IDs and
24 active controls, with a neutral render matching all 177,721 source pixels.
That evidence qualifies the earlier export mechanics. It does not establish
finished artwork or the requested latest likeness.

[Playback verification](verification.json) records desktop and phone GUI
checks, exact neutral pixels, all three clips, pause/reset/reduced motion,
browser integrity rejection and actual same-canvas retry. It also records
1,203 successful Core update/render samples across the three motion timelines.

The six reserved eye/gaze/mouth controls remain disabled. Latest base artwork,
concealed joint paint, independent aligned facial layers, blink/speech
keyforms, broad poses, walking, clothing changes and equipment animation
remain unfinished. The new clips and preview do not modify the qualified
export, original source layers or readiness flags. See the
[authoring guide](../../../../../docs/architecture/LIVE2D_AUTHORING.md) and
[runtime foundations](../../../../../docs/architecture/LIVE2D_RUNTIME_FOUNDATIONS.md)
for those remaining contracts.
