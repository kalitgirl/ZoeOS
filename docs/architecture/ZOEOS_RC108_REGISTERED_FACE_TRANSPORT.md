# RC108 — integrity-preserving registered face transport

RC107 modified the exact canonical HTML covered by the primary loader's
SHA-256 check. Its SHA-256 was b8def58699d47a9ae1e4dc0b0209511ca6c0a0ffc52aa4879b71bff00de7307b,
not the pinned 8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86.
Restored the exact original Git blob 528cd72ba6861393a5bfdb35fde696a5e3fce2e1.
Computed SHA-256 of original, existing distal repair, existing IK repair,
and RC107 registered face source from retrieved repository text; all four
match the existing or newly pinned digests. No pin bypass or body changes.

The existing primary loader now optionally fetches the registered face
script, verifies its digest and inserts the script and exact draw hooks
after the existing source and body-repair checks. The legacy original
head remains the fallback. No Live2D facial parameter activation.

Trusted local UI opt-in: window.ZoeV510RegisteredFace.enable(true).
Inspect .status() for availability. Existing app setStatus metadata is
forwarded via .publish(), after opt-in. Only five finite bounded channels
(gaze X/Y, left/right closure and mouth opening) are forwarded. A state
older than one second since local publication is not transmitted. This
is a receipt TTL, not a cryptographic generation timestamp. Invalid
or absent facial state resets the extension to the original renderer.
The sandbox's existing parent source, token, version and pose validation
are unchanged. RC107's manual full-body review remains available at its
historical commit; RC101's independent manual review remains in-tree.
The signed source itself no longer contains RC107's direct manual checkbox.

Executed 32 source, selection, validation and syntax assertions plus
10 receiver assertions in the JavaScript tool environment, using
actual repository source and simulated browser messages. No real iframe,
canvas drawing, full application, physical playback or wardrobe check
was executed. Node regression wrapper committed but not executed.
No live host behaviour update loop is connected yet; this consumes
metadata when it is delivered, not a new automatic blink/voice clock.
Head rotation and expression channels remain unbound. Default off.
No paid services, new mandatory dependencies, deployment or merge.
