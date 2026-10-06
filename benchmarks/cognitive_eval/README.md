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
claim. It must be revalidated before a later paid comparison.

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
