# RC93 — v5.10 mouth registration candidates

Open review.html locally in a browser to compare the actual original v5.10 head
with the two registered mouth candidates and inspect the underpaint. The review
is self-contained and makes no network requests. The source head is the exact
embedded 136 × 147 layer; the six-layer high-resolution reference head is not
substituted. Existing body, hair, face, eyes and lash artwork is untouched.

Generate the individual review PNGs from a checkout containing the exact
pinned source files:

    node character/zoe-v510-facial-registration/register-mouth.cjs . /tmp/zoe-mouth-review

The algorithm was run twice on actual retrieved PNG bytes in the JavaScript
tool environment. PNG chunk CRC and decompressed Adler checks, output decode
roundtrip, and outside-mask RGBA/alpha isolation were executed. The Node
filesystem wrapper and its Git-blob verification were not executed. Source
landmarks are manually estimated, and the two visually imperfect results
are authoring candidates only. No actual runtime lip-sync, deformation
or eyelash animation is certified.

The binary blobs were created but could not be safely attached through the
available Git tree interface; review.html embeds the exact generated images
and the generator recreates the individual PNGs. No second runtime rig,
no new provider, no paid tools, no merge.
