# ZoeSurfaceCorrect integration verification

## 0.1.1 reference snapshots

The snapshot update fixes a reference-file race in the 0.1.0 host integration:
the request hashed a reference, then correction and verification reopened its
original path. A file replaced during inference could therefore change the
accepted result without changing the recorded input hash.

Requests now use private copies of the exact validated bytes for tattoo,
identity, and style conditioning and verification. Reads have a hard byte cap;
temporary copies are cleaned up on every exit. Reports retain original paths,
include ordered identity/style hashes, and recompute nested fingerprints after
restoring public path labels. The existing owner gate, offline model loading,
bounded retries, final verification, and outside-region pixel protection remain
in place.

The regression suite deliberately replaces references during a substituted
inference call. It accepts a candidate matching the captured reference and
rejects a candidate matching only the replacement. Other cases check byte
provenance, cleanup, public paths, fingerprints, and bounded reads. The dedicated
CI workflow selects both SurfaceCorrect test files.

This change does not validate a real model or change the similarity metric.

Local validation on 22 September 2026, based on main `9ae0844`:

- 25 SurfaceCorrect image, HTTP, and snapshot tests passed (11 new regressions).
- All 13 ImageGen smoke scripts passed with `PYTHONPATH=.`.
- SurfaceCorrect registration and skill-package smoke checks passed.
- All 17 skill-package layout tests passed.
- Independent review found and resolved an alias/symlink capture collision;
  the added regression and a temporary-root alias test passed.

These checks use real Pillow verification and substituted inference. This host
has no configured model weights, Torch/Diffusers runtime, or detected NVIDIA
runtime. GitHub CI results are tracked on the pull request separately.

## Original integration baseline

Integration base: GitHub `main` at
`ae67a0f5b3874b3ad54ab90be3b074458e2373e7`.

ZoeOS already includes ImageGen v1.0.3 tattoo detailing,
similarity verification and perspective alignment. This change adds the
ZoeSurfaceCorrect 0.1.0 host integration without replacing that implementation.

## Changes

- Discoverable experimental `surfacecorrect` package and structured request parser.
- Main ChatBox executor using existing orchestration, permissions and receipts.
- Local image validation, preview plans, standalone verification, and bounded correction.
- Forced offline model loading, preserved identity/style references and retry seeds.
- Exact decoded RGB preservation outside the union of specified target rectangles.
- Verification of every target on the final composite before publishing an image.
- JSON-safe results, PNG output, verification report downloads and SHA-256 provenance.
- Existing owner-session protection for image access and artifact routes.
- Dismissible result panel within the existing UI, with responsive placement.
- Dedicated CI workflow for image/HTTP integration tests; registration assertions updated for the new skill.

The original PR #324 retained the v0.94.0-p7-bound README, HTML shell and runtime
workflow unchanged. The subsequent combined feature integration preserves those
exact historical bytes in `releases/source-baselines/` while independently testing
the current files. The panel uses the existing shell element, creating it only
if absent; `zoeos-surfacecorrect.yml` runs alongside the other checks.

## Local validation on 2026-09-17

Python 3.13.7, Pillow 12.3.0, Node.js 24.14.1. CI uses Python 3.11.

| Check | Result |
| --- | --- |
| `python -m unittest discover -s tests -p 'test_surfacecorrect.py' -v` | 14 passed |
| `python tests/smoke_test_v_surfacecorrect_001.py` | Passed |
| `python tests/smoke_test_skill_package_layout.py` | Passed |
| `python -m unittest discover -s tests -p 'test_skill_package_layout.py' -v` | 17 passed |
| All `tests/smoke_test_v*.py` | 154 scripts passed, including ImageGen and SurfaceCorrect |
| Optional model client, avatar image decode, and UI document structure | Passed |
| ZoeVoiceGen Studio contract and HTTP suites | 75 tests passed |
| Python compile check of integration, UI, skills and launcher | Passed |
| Syntax checks of all eight browser JavaScript files; avatar rig Node tests | Passed |
| Browser: owner-session launch, ChatBox help and synthetic image verification | Passed; verification report link displayed |
| Browser: result panel placement and dismissal | Passed; checked desktop and 390-by-844 viewport |

The first integration run found a macOS temporary-directory symlink mismatch
in one test expectation. The expectation now compares resolved paths while
still checking that repeated spaces survive ChatBox parsing. The first broad
regression run also caught the v0.94.0-p7 hash guard; retaining the pinned files
and rerunning that guard resolved it. JavaScript syntax was rechecked after
moving panel creation into the response renderer.

The image tests run the real Pillow similarity pipeline on synthetic fixtures,
substituting the inpainting backend. They exercise retries, later-pass damage to
an earlier target, pixel protection, reference forwarding, failed receipts,
partial-save cleanup, and actual local HTTP authorization and downloads.
The 169-command local validation batch covers compilation, package checks,
154 smoke scripts, the four runtime CI unit-test suites, JavaScript syntax,
and avatar rig tests. The initially failing release-integrity command passed
on rerun after the pinned files were restored. SurfaceCorrect's 14 tests and
the 75 Voice Studio tests were run separately.

## Model-quality limitation

No real model inference or tattoo-quality acceptance test was performed. Model
weights are not bundled. Inspect actual corrections on configured local hardware
before making quality claims. Structural similarity is not proof of an exact
tattoo match, and full cylindrical unwrapping remains unimplemented.

See [the usage guide](../skills/surfacecorrect/README.md) for requests and runtime
configuration.
