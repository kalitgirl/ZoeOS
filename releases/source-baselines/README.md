# Frozen implementation evidence

These exact source bytes come from repository commit
`ae67a0f5b3874b3ad54ab90be3b074458e2373e7`, before feature integration.
The p7/p8 stable-step JSON and checksum files are unchanged. Their original
implementation hashes are verified against these snapshots only for paths
intentionally superseded in this integration. All other implementation paths
continue to verify against current files.

The `.txt` suffix prevents archived Python/JavaScript/workflow files from being
executed or discovered as live code. Current implementations must pass the full
regression, image, scanner and browser suites independently. Historical evidence
is not proof that current code passed or is a stable release.
