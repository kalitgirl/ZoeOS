# ZoeOS si30 source patch archive

This branch stores the si30 incremental source patch as deterministic gzip data encoded in Base64. It is an archival development artifact, not an application deployment.

## Restore the patch

1. Download `incremental.patch.gz.b64`.
2. Base64-decode it, then gzip-decompress it to `si30.patch`.
3. Apply `si30.patch` from the directory containing the extracted si29 `source_overlay/` directory. The patch updates the si29 Git tree provenance module, manifest and documentation, and adds the si30 commit-object binding tests.
4. Run the source overlay regression suite before considering integration.

Example decoder using Python's standard library:

```python
import base64, gzip, pathlib
encoded = pathlib.Path("incremental.patch.gz.b64").read_bytes()
pathlib.Path("si30.patch").write_bytes(gzip.decompress(base64.b64decode(encoded)))
```

## Integrity

- Parent si29 ZIP SHA-256: `408b767f4d3b48e4874a7eb00d55996380b98178bc262e2444948fa989b5724c`
- Complete si30 ZIP SHA-256: `2afa234a92556bb932fe93c7c3d07f42e70d3ca7a014cb99633605c399dff8db`
- Gzip patch SHA-256: `ab3e7b16fb392ff2e9d391b0cc2bafac744196e47767a1e6b466876dbc5417dc`
- Base64 patch file SHA-256: `4236ef48383280cc0b48bc49431b3378b625c65d7f0531505983e006273f8dad`

The candidate also passed a real local Git commit-tree/cat-file end-to-end smoke. The ZIP is attached to the ChatGPT conversation. The Library upload was blocked by the account's storage limit. This branch is isolated from `main`; no application integration, merge, deployment or promotion occurred.
