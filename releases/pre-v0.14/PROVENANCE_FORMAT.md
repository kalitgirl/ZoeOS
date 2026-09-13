# Provenance manifest format

Each reconstructed version must record:

```json
{
  "version": "v0.x.0",
  "status": "complete_snapshot_found | partial_evidence_found",
  "source_commit_sha": "<sha-or-null>",
  "source_paths": ["<repository paths>"],
  "notes": "<what is and is not proven>"
}
```

No release is marked complete unless the repository evidence supports a complete snapshot.
