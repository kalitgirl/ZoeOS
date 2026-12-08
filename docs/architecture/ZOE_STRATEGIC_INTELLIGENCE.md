# ZoeSpeech RC8 / ZoeEvolution — strategic comparison

The existing owner-gated Evolution skill now accepts
`/skill evolution strategy` or `/skill evolution compare strategies`.
It builds and verifies the ordinary proposal before computing the
read-only comparison. No additional planner, execution authority,
proposal schema or selection rule is introduced.

Four policy views compare benefit, confidence, testability, reversibility,
risk and the existing bounded outcome adjustment:

| View | Benefit | Confidence | Testability | Reversibility | Risk penalty |
|---|---:|---:|---:|---:|---:|
| Balanced | .30 | .25 | .20 | .15 | .35 |
| Risk first | .20 | .25 | .25 | .25 | .65 |
| Benefit first | .50 | .20 | .15 | .10 | .35 |
| Validation first | .20 | .20 | .40 | .20 | .45 |

Balanced uses the exact original verified scores. Other views are chosen
sensitivity scenarios, not probabilities, learned optimal weights or
comparable absolute scales. All use the original learning adjustment.
A strategy is dominated only when another is at least as good on all
positive axes and no riskier, and strictly better on at least one axis.
The report binds to the original proposal fingerprint and states whether
the original preference is unchanged across all views. It does not
automatically select a different candidate or authorize an action.

## Validation

Executed seven isolated Python unittest cases, all passed. Local files
matched the repository Git blob hashes:
- strategy_comparison.py: cc214f3aa5330fafea59cc01abf24a4ff605a6b0
- test_strategy_comparison.py: b421fe8f590196cbd8e0ecb3a8cf7228697d114a
- safe_evolution_proposal_engine.py: bbc12d2f0817ced1c13c1db423f3d2bdbf1f2f21

The tests exercise synthetic proposals with empty learned outcomes;
the unused outcome validator import was replaced locally with a
fail-closed fixture which raises if called. Therefore real outcome
evidence validation, the service/chat routing, full CI, and actual
strategic performance remain untested in this milestone. Run the tests
with the full repository dependencies for integration validation:

`python -m unittest discover -s tests -p test_strategy_comparison.py -v`

No paid API or dependency added. Existing approval, tests, rollback
and protected identity rules are unchanged.
