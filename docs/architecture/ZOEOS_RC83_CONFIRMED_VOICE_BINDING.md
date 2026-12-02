# RC83 — confirmed speech binding through memory completion

The opt-in RC81/82 confirmation path now binds the exact reviewed
user text to its generation. The trusted host must call
claim_confirmed_voice_text(generation, owner_authorized=True) once
to receive that text and enter THINKING. Ordinary advance to THINKING
cannot bypass this handoff for a bound turn. Existing legacy trusted
turns that do not use speech confirmation remain compatible.

Completion of a bound SPEAKING turn accepts only the exact claimed
user text; mismatches return false without recording or closing the
current turn, allowing the trusted host to correct or cancel it.
Cancellation, a failed state transition that invalidates the turn,
and normal completion clear the bound reference through the existing
lifecycle. No new memory storage or retention policy is introduced;
eligible completion still delegates to the existing memory bridge.

Local execution: python -m unittest discover -s tests -v
24/24 passed in 0.018s (19 RC80–82 tests plus five RC83 checks).
The selected-source fixture uses the existing actual state, activity,
transcript and lifecycle modules, mocked recognition, activity bus,
chat gate and memory bridge, and a minimal transcription dependency.
Actual local tested Git blobs match the committed files:
- ac3184bfdc81a5c201310cf7c56dfb9637f365f0
- 9780fdab510be35e581add0773292520a02c1ac4
- 9a2246d0c251441e9604a4fba932a7fdaade27de

The runtime wrapper was committed but not exercised in the complete
application. The claim hands text to a trusted host; it does not itself
invoke the cognitive model or bind the generated assistant reply.
A host must revalidate the generation at subsequent boundaries;
legacy turns remain outside this opt-in text-binding contract.
No persistent storage test, actual speech inference, full application
suite, browser integration or hosted CI success claimed. No paid
services, new dependencies, activation or merge.
Next: bind the cognitive response to the same turn, using the existing
memory context and model route without automatic duplicate recording.
