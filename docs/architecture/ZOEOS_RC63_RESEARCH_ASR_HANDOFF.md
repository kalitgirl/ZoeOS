# RC63 — research ASR / voice turn handoff

Adds an opt-in helper for trusted host code, binding an exact existing
LISTENING voice turn generation to an RC62 research admission generation.
Owner authorization is required. Claim checks the binding, current
voice turn, and completed ticket under runtime._lock, then consumes the
ticket once under the admission lock. Lock order is runtime -> admission;
inference must run outside the runtime lock. No state transition,
transcript submission, speech or memory mutation occurs.

The caller owns the Admission and ResearchHandoff instances. Bind after
the existing lifecycle has begun a listening turn; call admission.transcribe
with binding.asr_generation outside the runtime lock; then claim the
returned ticket through the helper. Call revoke at interruption or
shutdown. Stale claims after cancellation, replacement or state advance
are rejected. Automatic lifecycle hooks are not installed: cancellation
of the underlying worker is not immediate unless the host calls revoke
or binds again. The helper is not a production security boundary or a
proof of external resource shutdown. A claim is a research-evidence
decision, not permission to send text after the lock is released.

Executed 8/8 focused tests locally (0.004s) against exact committed
source copies, real TurnState and Admission, simulated supervisor,
minimal runtime fixture and real threads. Four Git blob hashes matched:
- e4b78e45d10d28cb5a64363f7a13adff75bf680f handoff
- 3a26abe55ea5174432396a0281c519ad827a505b tests
- 17bb16c5b5deecd0dbcdf90391befc4cf89bda0f turn state
- f824debdc92a79f6930ef1e25c2630cdaa16caec admission

No fresh full-suite or RC62 standalone rerun, actual runtime integration,
real ASR inference, CI, microphone, playback, memory or latency
validation. No new dependencies, paid compute, production routing,
merge or deployment. Next: explicit opt-in runtime lifecycle hooks
and test cancellation propagation using the real lifecycle and
supervisor, still without sending research metrics to conversation.
