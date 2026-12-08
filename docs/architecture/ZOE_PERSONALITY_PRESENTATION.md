# ZoeSpeech RC11 — personality presentation and continuity

Four owner-selectable presentation modes are available through the local
memory-enabled ChatBox: /personality show and /personality set natural,
creative, focused, or calm. The selected mode persists in the existing
private memory store until changed or cleared. No new avatar, creator
identity, DNA, permissions, or independent model is introduced.

The profile combines existing attached CharacterContinuity personality
tendencies (when available), the selected mode, and active explicit
communication preferences, in that precedence order. The current user
request and existing identity/accuracy/permission requirements remain
authoritative. Only fixed, allowlisted host phrases are supplied to the
cognitive model; arbitrary stored text is not promoted to instructions.
Model use requires the existing ZOEOS_MEMORY_MODEL_CONTEXT=1 opt-in.
A remote provider can receive these style hints if configured.

Mode settings are presentation choices, not changes to the Chronicles
journal or numerical personality traits. Existing host-validated
Chronicles events may influence future presentation defaults once the
continuity state has been loaded. Goals, execution receipts and acoustic
signals do not themselves change personality traits. No new autonomous
learning or direct Chronicle event admission path is introduced.
Voice pace remains a phrasing hint, not a change to synthesis speed.
The existing memory clear operation resets the mode to natural but
does not delete the separate trusted-host character Chronicles.

## Validation

Executed 14 tests locally with Python 3.13.5: nine profile-policy tests
and five real private-memory persistence tests; zero failures/skips.
Verified exact local Git blobs:
- personality_profile.py: b4d4932da9807b7a704e2d0a7a520e94f917daef
- test_personality_profile.py: c4794c3c938890ec70c4df0618382f29a4a4e69a
- test_personality_persistence.py: f469e8755e01a4f9000ebe54404d4d24f48b12c7
- conversation_memory.py: a90ed0e8ce2b82a81a4d3d602d073b95efe2f5d9
- conversation_style.py: 8164732d17a537b7c4e0c5a043062c641e4788ec
- goal_memory.py: a4228804bcbf7341fd6007d4d57545ba0557917e
- memory_salience.py: b11ca3c17caca3426fa1b487215fb65abf5c5a92

Run: python -m unittest discover -s tests -p 'test_personality_*.py' -v

Tests cover mode resolution, explicit preference precedence, bounded
traits, identity flags, restart, clear and simulated storage failure.
Actual avatar/Chronicles loading, ChatBox/HTTP authorization, provider
responses, full integration and repository CI remain unverified. No
paid dependency or new external API introduced. No deployment or merge.
