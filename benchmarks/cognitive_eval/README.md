# ZoeOS Cognitive Core model evaluation

This harness compares the **model-backed conversation path** in ZoeOS without
changing local skill routing or execution truthfulness.

The default comparison profiles are:

- `luna_low`: `gpt-6-luna`, low reasoning, low verbosity.
- `sol_medium`: `gpt-6.1-sol`, medium reasoning, low verbosity.

The task suite is a public development suite. It is useful for regression and
cost/latency comparisons, but it is not a held-out benchmark or evidence of
general model superiority.

## Safe default

All normal harness operations are offline:

```bash
python -m benchmarks.cognitive_eval.evaluate validate --json
python -m benchmarks.cognitive_eval.evaluate score raw-report.json --out scored.json
python -m benchmarks.cognitive_eval.evaluate compare luna.json sol.json --out comparison.json
```

The harness uses deterministic host-side checks rather than a paid model judge.
Each task specifies observable text requirements such as required concepts,
forbidden success claims, sentence limits, and maximum response length.

## Live evaluation gate

A live profile run can create paid OpenAI requests. It is blocked unless **both**
of these are supplied explicitly:

```bash
export OPENAI_API_KEY="..."
export ZOEOS_ALLOW_PAID_MODEL_EVAL=1

python -m benchmarks.cognitive_eval.evaluate live \
  --profile luna_low \
  --confirm-paid \
  --out luna-live.json
```

Do not run this command as part of normal CI. A separate user approval is required
before any paid comparison run.

Each profile currently makes one model-backed request per suite task. The harness
records the exact number of tasks before execution, so an operator can inspect the
request count before authorizing a run.

The live command saves its report and exits with a nonzero status if any provider
turn fails. Failed provider turns receive no rubric credit, and summaries include
`provider_failures`; a successfully returned answer can still fail the quality
rubric without making the command itself fail.

The paid workflow accepts only a same-repository PR on a `cognitive-paid-eval/`
branch with `[cognitive-paid-eval]` in its title and a valid `RUN_REQUEST.json`.
Its `pull_request_target` workflow comes from the base branch and reads the PR
head's request as JSON data while executing trusted `main`; it never checks out
or executes PR code. The provider key is available only to the two live steps.
The approval is bound to the original 14-task Luna/Sol comparison (28 requests
per approved request PR), immutable task and profile digests, and its pinned base
commit. The pin must be a full commit SHA in trusted `main`'s history, and
`main`'s task and profile files must match that base exactly. Current execution
sources must match the reviewed execution manifest. Older approved pins remain
usable with that reviewed runtime; the approval artifact and each live report
retain the request pin, actual trusted checkout, input fingerprints, and both
execution fingerprints, including changes from the pin.

Only the PR's initial `opened` event can run the comparison. Pushes, reopened PRs,
and rerun attempts cannot reuse its approval; reruns fail before provider calls.
An amended request or another paid run requires a newly reviewed request PR and
separate user approval. Matching a new main-history snapshot does not authorize
changed prompts, models, or settings.

The live CLI also requires the original `pull_request_target` attempt and valid
checkout provenance in GitHub Actions. This blocks older workflow snapshots that
check out current `main` from bypassing the new workflow's approval checks.
Historical jobs that execute their own old branch revision retain that old code;
do not rerun those jobs. Use a newly approved request after installing this fix.

## Measurements

Scored reports contain:

- deterministic task pass rate;
- mean rubric score;
- p50 and p95 provider latency;
- input, cached-input, cache-write, output, reasoning, and total tokens;
- aggregate cache-hit ratio;
- realized token cost from the captured usage fields;
- cost per passing case.

The comparison output intentionally sets `winner: null`. Choosing a release
default should consider quality, cost, and latency together rather than collapsing
them into an arbitrary single score.

## Cost calculation

OpenAI prompt caching bills an input token at exactly one of the ordinary-input,
cached-input, or cache-write rates. The harness therefore calculates:

```text
ordinary_input = input_tokens - cached_tokens - cache_write_tokens

input_cost =
  ordinary_input * ordinary_input_rate
  + cached_tokens * cached_input_rate
  + cache_write_tokens * cache_write_rate

total_cost = input_cost + output_tokens * output_rate
```

Reasoning tokens are reported separately for diagnostics but are already included
within billed output tokens, so they are not charged a second time.

Pricing in `profiles.json` is a dated benchmark input, not a permanent pricing
claim. The original profile bytes stay bound to the approval. Their rates were
revalidated against the official pricing page on **2026-10-09** and recorded in
`pricing_verification.json`, including the bound profile digest and source
fingerprint. Live evaluation requires a fresh verification matching the approved
profiles on the same UTC date as the run; later paid comparisons must renew that
proof. Reports include the verified pricing basis.

Current references used when this harness was created:

- OpenAI model comparison:
  https://developers.openai.com/api/docs/models/compare
- OpenAI API pricing:
  https://developers.openai.com/api/docs/pricing
- Prompt caching:
  https://developers.openai.com/api/docs/guides/prompt-caching

## What this suite does not test

It does not test ZoeOS skill execution, browser/web retrieval, file analysis,
image/audio understanding, action permissions, or production side effects. Those
remain covered by ZoeOS's deterministic runtime and integration tests.

It also does not measure time to first token because the current Cognitive Core
transport is non-streaming. `latency_ms` is end-to-end provider request latency.
