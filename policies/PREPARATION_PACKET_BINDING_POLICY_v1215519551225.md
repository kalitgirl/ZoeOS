# Preparation Packet Binding Policy v1.21.5.5.19.55.12.25

Before ZoeOS generates candidate changes, verify the learned preparation packet, bind it to a clean fingerprint-valid project snapshot, and require explicit changed files, tests, and rollback instructions. Reject files outside the bound snapshot and block network-dependent, destructive, promotion-required, or untrusted-command work. Binding-only; no execution or repository-mutation authority.
