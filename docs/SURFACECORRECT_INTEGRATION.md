# ZoeSurfaceCorrect integration verification

Base: `ZoeOS-main(4).zip`, archive commit
`ceebf79ce7776b3c8f404af9a915140979b65542`.

The supplied archive already includes ImageGen v1.0.3 tattoo detailing,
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
- CI step for image/HTTP integration tests; registration assertions updated for the new skill.

## Checks run

| Check | Result |
| --- | --- |
| `python -m unittest discover -s tests -p 'test_surfacecorrect.py' -v` | 14 passed |
| `python tests/smoke_test_v_surfacecorrect_001.py` | Passed |
| `python tests/smoke_test_skill_package_layout.py` | Passed |
| `python -m unittest discover -s tests -p 'test_skill_package_layout.py' -v` | 17 passed |
| Existing `smoke_test_v080.py`, `v090.py`, `v0100.py`, `v0120.py`, `v101_zoecode_host.py` | 5 scripts passed |
| Existing ImageGen smoke tests `001`–`013` | 13 scripts passed |
| Python compile check of integration, UI, skills and launcher | Passed |
| `node --check zoeos_ui/web/app.js` | Passed |
| Browser visual check | Not completed: browser blocked the localhost URL |

The image tests run the real Pillow similarity pipeline on synthetic fixtures,
substituting the inpainting backend. They exercise retries, later-pass damage to
an earlier target, pixel protection, reference forwarding, failed receipts,
partial-save cleanup, and actual local HTTP authorization and downloads.
The full repository regression suite was not run.

## Remaining validation and publication

No real model inference or tattoo-quality acceptance test was performed. Model
weights are not bundled. Inspect actual corrections on configured local hardware
before making quality claims. Structural similarity is not proof of an exact
tattoo match, and full cylindrical unwrapping remains unimplemented.

The result panel's CSS and JavaScript were checked in source, but desktop/mobile
visual behavior remains to be confirmed because the preview browser could not
reach the local test server.

The changes are prepared against the supplied archive. No GitHub branch, pull
request, or merge was created in this session because GitHub actions were not
available. Apply the accompanying patch on a branch based on the stated commit,
resolve any newer upstream changes, and run the repository's CI before merging.

See [the usage guide](../skills/surfacecorrect/README.md) for requests and runtime
configuration.
