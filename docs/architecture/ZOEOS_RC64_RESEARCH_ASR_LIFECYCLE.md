# RC64 — opt-in research ASR lifecycle hooks

The existing begin, advance and cancel functions now reconcile an
optional trusted runtime._research_asr_handoff with the authoritative
voice turn while holding runtime._lock. ResearchHandoff.sync binds an
active listening generation once and revokes the research binding on
exit from listening. Existing invalidate/interrupt paths use cancel,
so they also propagate research cancellation when their existing
authorization and resource conditions are met. Inference is not run
under the runtime lock. No automatic model loading or live routing.

The default runtime has no attached handoff and remains unchanged in
behavior. A trusted research host may attach a ResearchHandoff for
that runtime under its lock; it must own and close its Admission and
Supervisor outside the runtime lock. A research hook exception records
runtime._research_asr_hook_failed without overriding live lifecycle
behavior. This is a last-sync status flag, not proof of worker exit.
Cancellation signals the request event; actual process cleanup remains
the responsibility of the supervisor. No changes to owner checks,
resource-stop requirements, memory recording or speech authorization.

Local focused regression: 16/16 passed in 0.006s, eight RC63 handoff
tests and eight new lifecycle tests. Existing TurnState, Admission and
ConversationActivity were used, with a minimal runtime, mocked activity
bus/chat gate and simulated supervisor; actual Python threads exercise
in-flight cancellation. Final committed blob hashes matched:
- 1d1a1a38165d38d9862085bfab49cd0526a3ad7f voice_turn_lifecycle.py
- 993367be392e1efa8516cbf55875b9985f3acdb2 research_asr_handoff.py
- 0db3c2b28fed62cf8524e179bb1c1e35c07fb89d test_research_asr_lifecycle.py

Full runtime, actual spawned supervisor integration, real Whisper
inference, complete regression suite and hosted CI remain unverified.
No new dependencies, paid compute, deployment, live activation or
merge. Next: test explicit host attachment/detachment and lifecycle
cancellation against the real spawned supervisor with simulated model
execution, before attempting provisioned live recognition.
