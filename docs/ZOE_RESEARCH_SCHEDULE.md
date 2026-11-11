# Scheduled ZoeOS research discovery

The workflow `.github/workflows/zoe-research-discovery.yml` runs every Monday at 07:20 UTC and can be manually dispatched. It fetches an approved arXiv RSS feed and uploads a dated Actions artifact containing findings and a summary. The schedule becomes active only after the workflow is merged into the repository's default branch.

This workflow deliberately **does not** generate benchmark scores, run model-generated code, open autonomous code changes, or deploy anything. The separate offline research pipeline requires a real, independently measured benchmark snapshot. Until such a snapshot exists, collection alone is the honest outcome.

Research findings are untrusted input. Source links are provenance pointers, not proof of a claim. The collector currently rejects redirects and may fail if the feed endpoint redirects; a failed run must be investigated rather than presented as a successful discovery. Artifacts are retained for 30 days and are not a permanent research database. Persistent history across scheduled runs remains a future integration task.
