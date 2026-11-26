# Independent facial matte review

Reviewed the restored 29 original facial JPEGs at their native 1280 × 960 size.
This review covers facial background separation only. It does not establish
alignment with the full-body model, authored blink/speech keyforms, or production
activation readiness.

## Components and manual exclusions

Bounding boxes below use original source coordinates and half-open bounds
`[left, top, right, bottom]`. Measurements use the mask
`max(255 - R, 255 - G, 255 - B) > 8`; a lower threshold can expand the outer
antialiasing support by several pixels.

| Source suffix | Intended component bounds | Exclude / qualification |
| --- | --- | --- |
| eyelid-closed-skin-variant-a | `[305,111,1161,593]` | Detached lower-left fragment `[0,758,72,960]`; conservative selection ROI `[150,0,1280,700]` |
| eyelid-closed-skin-variant-b | `[174,197,1011,702]` | Detached upper-right fragment `[1254,205,1280,280]`; conservative ROI `[0,0,1150,900]` |
| mouth-open-tongue-extended-with-edge-content | `[159,16,979,936]` | Detached right neighbor `[1163,453,1280,888]` and tiny upper-right edge content; conservative ROI `[80,0,1100,960]` |
| mouth-open-tongue-extended-variant-b | `[139,32,1092,933]` | Tiny left-edge fragment `[0,238,23,272]`; conservative ROI `[80,0,1200,960]` |
| mouth-parted-variant-b | `[346,374,1116,803]` | Detached lower-right fragment `[1251,880,1280,960]`; conservative ROI `[250,250,1200,850]` |
| eyelid-closed-flat-variant-a | `[0,149,1192,960]` | Tiny right-edge fragment `[1264,648,1280,675]`. A separate neighboring skin strip is connected to the main panel along the bottom. The least colored separation band lies around y915–925; no fully white gap exists. A manual bottom exclusion creates a newly cut edge and must not be described as recovering the original contour. |
| eyebrows-two-shapes-combined | First `[161,171,965,351]`, second `[188,598,921,781]` | Retain both brows; remove the separate pink fleck `[573,310,615,335]` (812 threshold-mask pixels). |
| eye-open-with-brow-variant-a | Eye `[296,360,1175,879]`, brow `[302,52,1157,275]` | Two intended components; largest-component-only would erase the brow. |
| eye-open-with-brow-variant-b | Eye `[245,373,1104,893]`, brow `[274,90,1120,287]` | Two intended components; tiny unrelated edge specks can be omitted. |

Visual inspection found no separate neighboring object in
`mouth-open-tongue-visible` or `mouth-smile-open-teeth`; their main components are
the intended mouth.

The four rectangular closed-lid skin-patch sources already meet or cross source
canvas boundaries: curved-a (top/right), curved-b (top/left), flat-a
(left/bottom), flat-b (right/bottom). These are clipped painted patches, not
recoverable complete free-standing contours. `mouth-closed-variant-a` also
touches the source left/right boundaries. Keep this clipping information in the
manifest; background cleanup cannot supply missing paint.

## Acceptance criteria

1. Preserve every original JPEG byte-for-byte and record its source hash.
2. Keep output canvas size and painted-feature coordinates unchanged. A trimmed
   derivative is acceptable only with explicit source-coordinate offsets.
3. Determine exterior white from connected background/topology, not an RGB white
   color key. Fully enclosed eye whites, tooth highlights and iris highlights
   must remain opaque, including near-white pixels.
4. Preserve source RGB and alpha255 in the trusted interior, at least 10 pixels
   from the retained exterior boundary. Alpha/color correction belongs only in
   the exterior antialiasing region; manual exclusions must be recorded.
5. The retained silhouette must contain no unintended alpha-zero pinholes or
   detached specks. Two-component source files intentionally retain their two
   painted objects. Missing source edges must be flagged, not silently filled.
6. Check white recomposition against the source, and inspect each result on a
   dark and mid-gray/checker background. An edge unmatting estimate can reproduce
   white accurately while still making a dark fringe or over-sharp contour.
7. Validate both alpha topology and the visible native-size result. Single-object
   component counts alone do not prove identity or good edge color.

Because the originals are blurred JPEGs already composited over white, their
exact prior alpha cannot be uniquely recovered. Any recovered soft alpha is an
estimated matte. Do not call it lossless alpha recovery. Interior pixel and
neutral recomposition checks can still establish precise preservation limits.

## Initial output review

The first generated head, iris, eye+brow and open-smile PNGs were inspected on the
viewer's dark background. Their internal whites/highlights survived and the
painted-feature positions appear unchanged. However, the iris, eye+brow and
mouth retain visible pale perimeter bands. The head contour is less affected but
looks sharper than the soft source.

The initial algorithm fixes alpha255 beyond eight pixels from the selected
boundary. These sources have blurred white contamination extending farther
inside that boundary. In the iris at x695, y195 (10 pixels inside support), the
output remains `[200,195,201,255]`; at y210 (25 pixels inside), it remains
`[101,87,100,255]`. The dark ring reaches `[68,51,67]` around 35 pixels inside.
The outer 16-pixel annulus contains 18,425 fully opaque pixels, median RGB
`[169,149,171]`.

Recommendation sent to root: estimate an adaptive wider antialiasing band
(approximately 32–40 pixels for the iris), preserving the deep trusted interior
and enclosed whites, then repeat the dark-background review. White recomposition
error below one does not establish good edge matting by itself.

The initial output is **not yet accepted for final edge quality**. This finding
does not alter the separate component/exclusion and preservation requirements.

## Wider-band output review

The next revision used 48 pixels for irises, 32 for the head, and 40 for other
facial sources. All 29 files independently passed native 1280 × 960 dimensions,
zero enclosed alpha holes, unchanged trusted-interior RGB, and white
recomposition max channel error at most one.

The thick pale iris ring was substantially removed. At x695,y190 the iris now
contains `[53,9,44,29]`, appropriately translucent dark pigment rather than a
fully opaque light edge. However, the wider nearest-core extrapolation produces
visible radial color streaks and amplified red/magenta exterior pixels around
irises and brows. These are visible on dark backgrounds.

The source JPEG's clipped/noisy channels cannot be inverted into an exact
white-recomposing foreground without occasionally amplifying their color error.
Recommendation sent to root: smooth the extrapolated reference-color field and
regularize the low-alpha foreground toward that field. Allow and quantify small
JPEG-edge recomposition differences where necessary. Keep the trusted painted
interior exactly unchanged. Do not treat a strict white-recomposition score as
more important than visible fringe quality.

This wider-band revision improves white halos but remains pending final edge
color review.

## Final regularized output review

The third pass smooths the extrapolated interior-color field (Gaussian sigma6)
and regularizes translucent edge RGB toward it. Independently viewed the iris,
eye+brow, two-brow and head outputs on a dark background. The thick white halos
and amplified magenta flecks are removed; the radial nearest-color streaks are
substantially smoothed. This pass is accepted as a **facial-source cleanup
handoff**, with the source/clipping/registration qualifications above.

Independently verified for all 29 final full-canvas PNGs:

- All remain 1280 × 960 RGBA at the original feature coordinates.
- Every restored original still matches its recorded SHA256.
- Expected one or two painted components; zero enclosed alpha holes.
- Pixels deeper than the recorded source-specific exterior band remain exact
  original RGB and alpha255.
- Sampled bright internal paint remains exact and fully opaque: 5,873 iris
  highlight pixels, 54,525 central tooth pixels, and 1,231 sclera pixels.

The deliberately estimated/regularized exterior changes white recomposition by
up to 16 in a channel at an edge pixel. The largest mean error over a complete
retained silhouette is 0.205653 per channel. This is the measured tradeoff for
removing white-matte contamination and JPEG chroma amplification; it is not
lossless alpha recovery.

This review does not approve placement against a body model, new expression
states, blink/speech deformation, or production activation. Clipped source
panels and the connected neighboring bottom strip in closed-flat-a remain
explicit limitations. The separate head-underpaint/feature-layer package needs
its own recomposition and hidden-skin review.

## Frozen fourth-pass confirmation

The final refinement limits forced enclosed-white opacity to holes more than
eight pixels inside the retained silhouette, so boundary JPEG specks do not
become opaque white pixels. Rechecked all 29 outputs and the same three bright
feature samples after this change. Native dimensions, source hashes, zero
enclosed alpha holes, exact deep-interior RGB and alpha255 all pass again.
The 5,873 iris highlight, 54,525 tooth and 1,231 sclera sample pixels remain
exact and fully opaque. Maximum and mean recomposition-error bounds are
unchanged (16 maximum; 0.205653 largest silhouette mean per channel).

Viewed the final iris again on a dark background: no return of the opaque pale
ring or bright magenta contour specks. The fourth-pass facial-source mattes are
accepted for the scoped cleanup handoff, retaining all qualifications above.
