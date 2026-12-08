# Optional revision-pinned local execution

Official upstream candidate revisions inspected 2026-12-08:

- Base: https://huggingface.co/Wan-AI/Wan2.2-Animate-2-14B-Diffusers/commit/7d48412d7b903ff3a89f4f5a960d99e1899605a1
- Distilled: https://huggingface.co/Wan-AI/Wan2.2-Animate-2-14B-Distilled-Diffusers/commit/59e4141466bcb1bf9733eca1bc78be6891c9fbdf

Both repositories display Apache-2.0 metadata. These references identify
candidate snapshots, not a complete independently verified checksum
manifest or a new policy approval.

A host can provide a CheckpointSelection to execute_plan or run_isolated.
It contains absolute cache_root and manifest_path, the selected model_id,
a full revision commit, and an independently obtained manifest_sha256.
The external JSON manifest must have schema_version 1, the same model_id
and revision, complete true, and a files object mapping every snapshot
file's relative path to its whole-file SHA-256. Git blob IDs and Xet IDs
are not interchangeable with SHA-256. A partial manifest must not be
marked complete. The repository does not ship a complete trusted manifest.

The executor verifies the snapshot before loading, supplies the local
snapshot path to the pipeline and component loader, and verifies the
snapshot again after component loading. It does not prove which files the
runtime actually opened or exclude mutations between checks. Component
loading behavior must be tested against the selected Diffusers version:
https://huggingface.co/docs/diffusers/api/modular_diffusers/pipeline

The existing unpinned path remains available, but neither path establishes
verified model provenance or generation readiness. No downloads, external
model redistribution, licence overrides or performance-profile promotion
are introduced. Review the applicable model licence before any distribution,
commercial use or change of deployment context.
