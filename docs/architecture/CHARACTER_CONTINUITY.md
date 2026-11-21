# Zoe character continuity v1 — DNA, Chronicles, personality evolution

**Status: replay-verified persistence, opt-in runtime loading and avatar metadata
handoff are implemented.** The browser uses signature-fidget preferences; fuller
gait and gaze integration remains pending in PR #418. The dialogue bridge below
adds conversational style guidance, not a ZoeVoiceGen voice change. Character
continuity is distinct from the existing *Evolution 0.3* self-development/CI
learning engine. Neither subsystem receives the other's history or edit authority.

## Sources of identity

The primary authority for Zoe's appearance is
'character/ZoeOS_Character_Manifest_v1.0.json' together with the owner-approved
character rig/source art. CharacterContinuity's initial identity references that
canon; it does not replace the reference images, rest pose, actual rig parameters
or any previously approved likeness. Changes in clothing, hair and emotion must
not regenerate a new face, scale body proportions or create a new character.

DNA is lock-on-enrolment. Fixed from the existing manifest: adult identity,
violet natural eyes, canonical face geometry and body proportions. The numeric
barefoot height and *natural* hair colour are intentionally NULL until the
owner confirms the actual baseline: pink dyed hair does not prove natural hair
colour. Use 'dna.confirm' exactly once for these two unknown properties after
verification; subsequent attempts and attempts to change any existing identity
fields fail. A later owner-directed canonical correction must be a separately
reviewed versioned migration, not a runtime style command.

## Event types

| Event | Expected payload | Admission |
| --- | --- | --- |
| 'dna.confirm' | field, value | Owner confirmed; one-time unknown enrolment only |
| 'appearance.set' | field, value | Validated styling fields only; no identity mutations |
| 'modification.add' | id, kind, location, description | Owner approved; unique ID; tattoo, piercing, modification |
| 'modification.remove' | id, removal_trace | Owner approved; preserves the record; trace may be null |
| 'personality.experience' | evidence_id, trait, signal (-1 to +1) | Trusted host, unique evidence; maximum trait change +/-0.02 |

Physical modifications have an explicit lifecycle. Removing a tattoo or piercing
does **not** erase the historical modification; the 'removal_trace' can describe
a remaining scar or mark when present. There is no mandatory scar, and no automatic
assumption that every removal leaves one.

Personality traits are not new DNA. They are mutable response tendencies that
adjust gradually from admitted evidence. No spontaneous model output may
assert an "experience"; only the trusted controller should generate an
evidence identifier after observing a real event, authentic owner feedback,
or a meaningful completed interaction. Persistent event records should not
store transcripts or secrets as evidence IDs.

The Chronicles export has a deterministic hash chain, sequence ordering and
replay validation. This prevents unnoticed accidental edits and detects
tampering without corresponding hash updates; **it is not an authenticated
signature or proof that evidence was true**. A trusted storage host still owns
access control, safe atomic persistence, journal backup and authorization.

## Minimal example

```python
from zoeos_integration.character_continuity import CharacterContinuity

zoe = CharacterContinuity()
zoe.apply("appearance.set", {"field": "hair_colour", "value": "lilac"})
zoe.apply("personality.experience", {
    "evidence_id": "owner-feedback-unique-1",
    "trait": "playfulness",
    "signal": 0.5,
}, source="trusted_host")
hints = zoe.semantic_motion_hints(energy=0.8, stress=0.1)
saved = zoe.export()  # Trusted host saves; no automatic disk write.
restored = CharacterContinuity.from_export(saved)

# Trusted owner-session host can persist an authenticated event atomically:
from zoeos_integration.character_continuity_store import CharacterContinuityStore
store = CharacterContinuityStore(project_root)
store.append("appearance.set", {"field": "hair_colour", "value": "pink"})
reloaded = store.read()
```

## Trusted persistence and access control

'zoeos_integration/character_continuity_store.py' uses the trusted project root's
'.zoeos_runtime/character/chronicles.json', not the development Evolution journal.
It serializes writes under a process lock, verifies replay and schema before any
append, refuses duplicate JSON keys, symlink journal paths and oversized files,
and writes each revision with a same-directory atomic rename and fsync. Failed
validation does not overwrite existing Chronicles data.

Use 'CharacterContinuityStore.append' only from a trusted authenticated
owner-session adapter with real owner-approval evidence, never directly from
model instructions or unauthenticated web clients. Passing an 'owner_approved'
boolean is not an authentication mechanism by itself.

## Renderer and voice handoff

The returned 'semantic_motion_hints' is pure data. An **opt-in bridge**
now exists in the same 'AvatarActivityController': instantiate it with
'AvatarActivityController(continuity)', or call
'avatar.attach_character_continuity(continuity)' on the existing controller.
'avatar.set_character_context(energy=..., stress=..., reduced_motion=...)'
refreshes 'avatar.current.metadata["character_continuity"]'. The same
activity controller retains its existing gestures, anchors, voice state,
interruptions and external semantic contract. Without opt-in, its previous
behaviour is unchanged.

The existing server enables this handoff only when the trusted host sets
'ZOEOS_CHARACTER_CONTINUITY=1'. Startup calls
'RUNTIME.load_character_continuity(PROJECT_ROOT)', which replays the private
Chronicles before attaching the resulting state to the same avatar controller.
An invalid journal aborts that startup path. A later explicit trusted reload
that fails verification leaves the previously attached state unchanged.

The browser's existing 'app.js' validates this metadata through
'character-motion-policy.js' and uses signature-fidget weights during eligible
idle activity. Gait/pace policy helpers exist, but the main integrated renderer
does not yet consume those character preferences. Fuller gait and gaze intent
integration is tracked separately in PR #418; it must not be described as already
running on main.

The existing ZoeMotionRig and ZoeGaitPose keep authority for physical locomotion, UI-safe
anchors, interruptions, reduced-motion preferences, planted-foot calculations,
head/eye motion and fallbacks. Further integration may read 'preferred_gait', 'pace_bias',
'gesture_expressiveness', 'signature_fidget_weights', 'stance_style',
'gaze_curiosity' and 'idle_curiosity' as bounded selection preferences. The
'speech_tone_hints' are only abstract performance preferences, not a voice swap.

The continuity handoff does not register new gait types, replace the running
renderer, mutate the voice controller, or trigger walking by itself.
ZoeVoiceGen can later consume semantic speech/style signals through
its existing controller without changing Zoe's voice identity. Avatar and
voice identity therefore remain independently locked even as gesture and
speech habits evolve.

## Dialogue style handoff

'RUNTIME.character_dialogue_style()' supplies a trusted, read-only snapshot of
the canonical identity identifier and 'speech_tone_hints': warmth, spontaneity
and verbosity preference. It reads the currently attached, verified character
state; it does not read arbitrary chat-supplied paths or append Chronicles.

The server wires this method to the optional
'ZoeCognitiveSession.character_style_provider'. It returns no profile until
character continuity is enabled. The cognitive session obtains a fresh snapshot for each model turn
and translates the bounded numeric hints into fixed style guidance. Explicitly
reloading verified Chronicles through the trusted runtime therefore updates
later turns without replacing the cognitive session. A failed reload retains
the last verified character state. Without opt-in, the base instructions remain
unchanged.

Only the canonical identifier and allowed numeric speech hints cross this
boundary. Chronicle event text, evidence identifiers, sources, appearance fields,
modification descriptions and history are not model instructions or dialogue
context. Chat and model replies gain no event-writing interface. The preferences
do not override user-requested tone or length, factual accuracy, identity,
privacy, tool permissions or truthful execution reporting. Warmth and spontaneity
are expression preferences, not evidence of actual feelings or lived events.

Developer Evolution results remain in their own CI/development journals. A passed
build does not become a personal experience or change the character's traits.
The deterministic dialogue tests verify instruction construction, persistence
and these boundaries; they do not evaluate a live model's personality or prove
that every provider will follow the guidance.

## Validation / next integration gates

1. Run: 'python -m unittest discover -s tests -p "test_character_continuity*.py" -v'.
2. Verify every malformed event leaves the state and chain unchanged, every
   export replays to the same state, and avatar/runtime bridge tests pass.
   Run 'python -m unittest tests.test_character_dialogue_continuity -v' for
   dialogue persistence, reload, opt-out and instruction-boundary coverage.
3. Retain trusted-host-only writes, backup and migration/version management;
   runtime loading is implemented, but there is no public endpoint for fabricated
   experiences or owner approval.
4. Validate the pending gait and gaze integration separately, keeping v5.10
   primary and the existing fallback intact. Test realistic moving and stationary
   scenes, gaze, head, outfits and voice attention on the running Intel Mac.
5. Provide owner-reviewed appearance-modification UI; obtain authoring layers
   for tattoos/scars and do not show unpainted features by merely changing
   metadata.
6. Keep the developer *Evolution* CI journal separate from character Chronicles.
   A development build result must never be misconstrued as a personal life
   experience or permission to change Zoe's identity.
