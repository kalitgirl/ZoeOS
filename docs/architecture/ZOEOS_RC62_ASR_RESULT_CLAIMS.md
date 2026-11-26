# RC62 — one-shot research ASR result claims

RC61's advisory current() compared generation and sequence values, so a
reconstructed ticket or a ticket matching a failed request could pass.
RC62 tracks the exact completed in-process ticket object instead. A
generation is open only after begin(); cancel(), begin(), close() and
admission of a newer request revoke unclaimed prior tickets. claim()
linearizes single consumption against those operations under the gate
lock. Failed inference cannot create a completed ticket.

The trusted consumer calls claim(result['ticket']) before using that
result. A successful claim is not a guarantee that the turn remains
current after the lock is released. A future integration must coordinate
claims and actual conversation state mutation under a shared commit
boundary, and must bind the admission generation to the existing voice
turn generation. The ticket is an in-process capability, not an external
authentication credential or serializable token. Existing research
workers return metrics only, not transcript text. No live routing,
memory mutation, UI changes or production activation.

Executed the eight admission tests locally using the exact final source
and test files; all passed in 0.003 seconds. The four RC61 scenarios
were rerun with the four new tests covering forged tickets, double claim,
cancellation requiring a new begin, failed request revocation and racing
consumers. Git blob hashes of the tested local copies matched the
committed blobs:
- f824debdc92a79f6930ef1e25c2630cdaa16caec
- 9c727f3bd95bdc670304c87db4150573569127b0

Tests use a simulated supervisor and real Python threads. No real ASR
execution, full suite, CI, actual conversation handoff or model quality
claimed. No dependencies, paid services, deployment or merge.
Next: a shared voice-turn commit boundary with owner authorization,
generation matching, explicit cancellation and no automatic speech
or memory side effects from research metrics.
