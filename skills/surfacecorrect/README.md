# ZoeSurfaceCorrect 0.1.1

ZoeSurfaceCorrect connects ImageGen v1.0.3's tattoo correction and verification
pipeline to the main ZoeOS ChatBox. It is an experimental skill within ZoeOS.
It uses the existing rotation, aspect, shear and keystone alignment, sequential
reference-conditioned inpainting, and bounded similarity retries.

## Use from ZoeOS

Start ZoeOS normally and open its printed `/session/<token>` owner-session link.
The existing owner cookie authorizes local image access and result downloads.
Use local image paths on the machine running ZoeOS; this initial integration
does not add an image-upload or region-selection control.

Enter `/skill surfacecorrect status` to check configuration, or paste a request
like this into the main ChatBox after replacing the paths and coordinates:

```text
/skill surfacecorrect {"action":"plan","source_image":"/absolute/path/portrait.png","tattoo_targets":[{"target_id":"arm","reference_source":"/absolute/path/tattoo-crop.png","bbox":[120,200,240,380],"description":"the supplied arm tattoo"}]}
```

The default action is `plan`; it validates the inputs without changing an image.
Use `"action":"verify"` to compare the existing region to its reference and save
a report. For correction, use `"action":"correct","execute":true` in the same
request. The ChatBox shows the result and links to its report and accepted PNG.
An unsuccessful comparison is reported as below threshold, never as a match.

`bbox` is `[left, top, right, bottom]` in decoded image pixels, with right/bottom
exclusive. Coordinates must be within the source image. Crop the reference
to the intended tattoo. Files are decoded in their stored orientation; normalize
phone-photo orientation before choosing coordinates. Inputs are converted to RGB;
alpha channels and EXIF metadata are not retained in corrected PNGs.

Optional request fields:

| Field | Meaning |
| --- | --- |
| `prompt`, `negative_prompt` | Scene context and exclusions for inpainting |
| `seed` | Base seed; each target and retry uses ImageGen's deterministic offsets |
| `identity_references`, `style_references` | Up to eight existing ImageGen reference objects each, with local `source` paths |
| `tattoo_similarity_threshold` | Structural-similarity threshold, 0.50–0.99; default 0.84 |
| `tattoo_similarity_retries` | Retries after the first attempt per target, 0–6; default 2 |

There may be one to eight targets. Every target needs a distinct `target_id` if
one is supplied. Images are limited to 32 MiB and 16,777,216 pixels each. Explicit
ChatBox requests retain spaces inside JSON strings and share the host's 4,000
character message limit; longer requests can use the Python entrypoint.

## Runtime requirements

Planning and verification need Pillow (`python -m pip install 'Pillow>=10,<13'`).
Correction additionally needs the dependencies and local model/adapters required
by `skills/imagegen/v1_editor.py`, notably:

- `ZOEIMAGEGEN_INPAINT_MODEL_PATH`
- `ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH`
- `ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH` when using identity references

See the ImageGen package for adapter weight, device and pipeline configuration.
No model weights are included. This skill forces `local_files_only=True`, including
when standalone ImageGen's network option is enabled. Configuration checks do not
prove that a particular model will load or produce acceptable output.

## Results and integration

The skill is discovered from its manifest. The main cognitive session routes
explicit requests and tattoo correction phrases to its executor, using the
existing permission checks, execution receipts and learning event hook.
Natural language without structured inputs returns help and performs no edit.

`SurfaceCorrectRunner.execute(payload)` raises on execution failures so the host
records a failed receipt. `skills.surfacecorrect.service.main(payload)` is the
serializable public entrypoint and returns `ok: false` on failure. A verification
operation may succeed while its `verified` result is false.

Accepted corrections preserve the decoded source RGB pixels outside the union
of the supplied regions. All targets are verified again on the final composite,
so a later pass cannot silently invalidate an earlier target. Below-threshold
corrections are rejected before publication. Saved reports contain input/output
SHA-256 hashes, similarity decisions, and per-target attempt/seed history.

Each request captures the source and tattoo, identity, and style references as
private, temporary copies of their validated bytes. Editing or replacing the
original files during a run cannot change its conditioning inputs or verification
references. Input reads are capped even if a file grows while being opened.
Snapshots are removed when the request finishes or fails.

Reports retain the original reference paths and record SHA-256 hashes for every
reference. Identity/style hash entries include their position in the supplied
list; this is separate from the optional adapter `index` field. Nested report
fingerprints are calculated from the published paths and values. These hashes
identify the bytes used for the run; they do not establish model quality.

Artifacts are stored under `.zoeos_runtime/surfacecorrect`. The existing owner
session protects `/api/surfacecorrect/health` and
`/api/surfacecorrect/artifact?artifact_id=…&kind=image|report`.

Similarity is a deterministic structural heuristic, not proof of exact tattoo
identity. There is no mirroring or full cylindrical unwrapping. Real-model image
quality has not been validated by the integration tests; those use synthetic
fixtures and a substituted inpainting backend.

## Validation

```sh
python tests/smoke_test_v_surfacecorrect_001.py
python -m unittest discover -s tests -p 'test_surfacecorrect*.py' -v
```

Integrated against GitHub `main` at
`ae67a0f5b3874b3ad54ab90be3b074458e2373e7`. See
[integration validation](../../docs/SURFACECORRECT_INTEGRATION.md).
