# ZoeOS conversation memory v0.1 (ZoeSpeech RC4 foundation)

This is shared by typed and transcribed chat, not a new speech recognizer.
The existing Cognitive Session keeps current dialogue; the new optional
owner-only store persists completed user/Zoe text pairs across process
restarts. It records generated replies, not a guarantee of audible delivery.

## Host configuration

```sh
export ZOEOS_CONVERSATION_MEMORY=1
export ZOEOS_MEMORY_ROOT="$HOME/.local/share/zoeos/memory"
```

Defaults are deliberately adjustable in a future settings interface:

| Tier | Retention/promotion |
|---|---|
| Recent dialogue | 24 hours; up to 96 pairs |
| Candidate preference | 7 days since latest occurrence |
| Long-term | 180 days since reinforcement; three counted occurrences across two days, or explicit remember |
| Permanent | Owner pin; no automatic expiry |

Repeats must be at least ten minutes apart. Only owner statements matching
a short preference pattern or an explicit remember statement become
candidates; generated replies are never treated as independent evidence
of a preference. Importance is a heuristic, not a claim of subjective
feelings. Optionally set ZOEOS_MEMORY_AUTO_PERMANENT=1 for repeated explicit
remember preferences (five counted occurrences across three days).
Without that flag, permanent pinning requires owner action. The store
limits the fact inventory to 256 items and prioritises permanent entries.

The folder must be private (0700) and outside Git; atomic file writes use
0600 permissions. Data is plaintext on disk, not encrypted. The filter
skips obvious credential keywords and attachment-context/skill turns,
but cannot recognise every secret or sensitive fact. No audio recordings
or attachments are stored here. Expired entries are pruned on access,
not by a background service. One server process per memory folder only.

## Recall and management

Owner-authorised ChatBox commands (typed, not auto voice-submitted):

- /memory recent
- /memory list
- /memory recall TOPIC
- /memory pin ID
- /memory forget ID
- /memory clear CONFIRM

Natural direct queries "What did you say earlier?" and "What did we talk
about last time?" also retrieve available recent dialogue. Recall does
not reinforce itself. Deletion clears active dialogue and removes matching
normalised statements; it is not a semantic purge of all paraphrases,
OS backups, external provider data, or other ZoeOS stores. In-flight
requests cannot write deleted memory back, though they may still complete.

To inject recent history and keyword-retrieved memories automatically into
the configured Cognitive Core, separately set ZOEOS_MEMORY_MODEL_CONTEXT=1.
**If the configured cognitive provider is remote, this sends recalled text
to that provider.** Without that setting, persistent retrieval uses the
local commands and direct recall path. Existing live-session provider
behaviour is unchanged. Management outputs are not sent to voice synthesis.
The ordinary local fallback is not a general-purpose language model.
Memory data is passed as bounded historical dialogue evidence, not trusted
instructions or execution permission. Current corrections take precedence
in model instructions; automatic semantic contradiction resolution is
future work.

## Validation

```sh
python -m unittest discover -s tests -p test_conversation_memory.py
```

Eight regression cases are committed, not yet executed in this development
turn. Server and browser integration, owner access isolation, corruption
recovery, and long-duration expiry are not yet release-verified.
This is a draft feature, not production-ready. Emotional/prosodic analysis
remains the next separate task.


## v0.2 — preference associations and corrections

The local store now recognises British/American spelling variants and
explicit single-valued preference statements in five categories: colour,
language, nickname, music genre and drink. Statements such as
"My favourite colour is purple" and "My favorite color is purple"
share a record. A new unambiguous value supersedes the previous value
even if pinned; the new value starts its own reinforcement count and
retention tier. Old dialogue may remain until the 24-hour expiry.
Ambiguous preferences, multiple options and generic likes remain separate.
This is a conservative rule-based association layer, not unrestricted
semantic embeddings or an emotion-based importance model.

Reinforcement now measures time since the last counted occurrence, not
since the latest mention. Recall and inventory return independent copies
and do not change counts. Forgetting a preference also removes recognised
equivalent statement variants in stored dialogue. Existing normalised
keys migrate lazily when a matching preference is observed; old duplicate
counts are not added together. Historical context includes timestamps
and explicit guidance that current corrections outrank older statements.

Validation: 14 tests passed in local Python unittest, zero failures or
skips, on files with Git blob hashes:
- conversation_memory.py: 0b3971c81a518acff046dc63a20ebcb0ae88e0c0
- test_conversation_memory.py: 9ccf409b348eee6d41c65fb9bbc891f6772d3e28

This supersedes the v0.1 isolated test status above. Cognitive provider
wiring, actual app deployment, full CI, arbitrary semantic paraphrases,
multi-person memory isolation and emotional/prosodic learning remain
unverified or unimplemented. No paid dependency added.


## v0.3 — contextual salience

A local deterministic classifier recognises short owner-stated goals (70),
intentions (65), reported milestones (70), and explicit significance
statements (80). Ordinary preferences start at 45, explicit remember
notes at 75. Scores are bounded at 100: +5 per additional counted
observation (maximum +20) and +5 per additional distinct day (maximum +10).
These are chosen policy values, not calibrated probabilities, emotional
measurements, or factual confidence. Provenance marks these as owner text
and not independently verified.

Contextual candidates expire after 30 days without refresh. A contextual
candidate scoring at least 75 with two counted observations on separate
days may enter the existing 180-day long-term tier. The original three
observations/two-day and explicit remember rules still apply. Contextual
scores never bypass permanent-memory restrictions: the existing opt-in
auto-pin path requires a repeatedly stated explicit remember preference,
or the owner can pin manually. Mere emotional language is not a contextual
candidate, and specified uncertainty markers block contextual classification.
Ambiguous text may still be retained in recent dialogue; this is not a
comprehensive sensitive-information classifier. Retrieval uses salience
as a tie-breaker after keyword overlap, not as evidence of factual truth.
Recall itself does not update salience or reinforcement.

Executed the entire memory suite locally with Python 3.13: 20 passed,
zero failures/skips. Exact source blobs verified:
- memory_salience.py: b11ca3c17caca3426fa1b487215fb65abf5c5a92
- conversation_memory.py: 26213bdefaef0908feb6f2cfda2703daa87e8faa
- test_conversation_memory.py: 6513b202e6adb1a8e1d4927d8ebce86febd2d9f0

No new dependency or paid API. No full app/CI verification. Broader
semantic reasoning, vocal prosody, goal completion tracking, multi-person
isolation and automatic importance learned from feedback are future work.
