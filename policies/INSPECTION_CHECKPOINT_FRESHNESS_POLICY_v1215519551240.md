# Inspection Checkpoint Freshness Policy v1.21.5.5.19.55.12.40

A ZoeOS self-improvement cycle may advance beyond project inspection only while the current fingerprint-valid clean project snapshot exactly matches the result fingerprint recorded by the successful stage-one `inspect_project_state` checkpoint. Any changed HEAD, file set, file metadata, or other snapshot change invalidates the old inspection and requires the cycle to restart with fresh project inspection. This guard is non-mutating and grants no execution or repository authority.
