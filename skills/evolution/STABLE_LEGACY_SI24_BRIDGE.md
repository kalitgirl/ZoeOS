# si26: Host-pinned historical si24 packaging compatibility

The issued si24 ZIP contains an inherited si23 release record alongside its
own build record and uses `candidate_releases/0.94.0-p17-si24/` rather than the
strict si14 canonical `candidate_releases/v0.94.0-p17-si24/` path. Its si23 and
si24 release-local `SHA256SUMS.txt` files also use directory-relative names.
The **unmodified strict si14 inspector must continue rejecting this raw ZIP**.

## Verified, bounded host workflow

1. Independently authenticate si23, si24 and si25 ZIP SHA-256 digests, plus
   the exact si23 and si24 build-record SHA-256 values; do not read pins from
   the candidate being inspected or from Zoe-authored text.
2. Supply these five pins and three absolute host-selected ZIP paths to
   `inspect_pinned_legacy_si24_bridge` in trusted host code. The helper checks
   regular-file/no-symlink status, size caps and once-read byte fingerprints,
   and stages read-only inspection copies under an isolated private directory.
3. Validate **original** full BUNDLE, SOURCE and release-local checksum
   coverage and all bytes for both si23 and si24. Only the exact historical
   release record paths are eligible; unexpected metadata fails closed.
4. Require inherited si23 release metadata in si24 to be byte-identical to
   the pinned original si23 archive. Require the exact three documented
   modified sources and the one added si24 test; reject extra changes/removals.
5. Build a *logical in-memory view* with canonical checksum paths, omit the
   authenticated inherited si23 metadata from si24 and move precisely the
   three si24 release files to canonical names. Neither issued ZIP is edited.
6. Apply the **unmodified si14 semantic inspector** to both logical historical
   views, while applying si14 directly to the unchanged si25 ZIP. Require
   exact si23→si24 and si24→si25 lineage references, independently pinned
   build-record hashes and source-file preservation.
7. Hand the deterministic report to the owner. A learning hook proposes an
   observation but writes no memory, changes no code and grants no authority.

This compatibility exception applies **only** to si23→si24→si25 and must not
be generalized to future bundles. Strict si25→si26 parent preflight still uses
the ordinary verifier. A valid historical chain is not proof of application
integration, author identity, Xcode compilation, CI, or production readiness.

Trusted-maintainer tests (not executable directives for Zoe):
`PYTHONPATH=source_overlay python -m unittest discover -s source_overlay/tests -p 'test_evolution_stable_*.py' -q`
