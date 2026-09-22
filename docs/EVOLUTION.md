# Evolution 0.3: proposals and automatic CI learning

Evolution is connected to the existing Cognitive Core and ChatBox. It works
without a model provider or API key. The same Zoe avatar remains in the interface.

## Use

Open ZoeOS through its normal owner-session launch link and ask:

- **What should we improve next?** — a ranked improvement proposal.
- **Prepare my next Evolution step** — a proposal bound to the current verified
  Evolution learning snapshot, also available as `/skill evolution prepare`.
- **Review your development progress** — counts of usable recorded outcomes.
- **Zoe evolution help** — supported requests.
- `/skill evolution status` or `/skill evolution propose` — explicit equivalents.

The reply includes the suggested change, its evidence or backlog basis, required
tests and rollback plan. The host returns the full structured proposal inside a
real `SkillExecutionReceipt`. Invalid evidence produces a failed receipt, not a
successful-looking suggestion. `GET /api/evolution/health` reports connection and
component version through the same owner-session gate.

These requests read local history. The existing session token, origin checks and
`files.read` permission remain necessary. Chat cannot supply journal paths,
observations, scores, candidate definitions, approval tokens or execution authority.

## Evidence and ranking

`service.EvolutionRunner` reads three existing journal formats, without creating a
second learning store:

| Source | Host default | Use |
| --- | --- | --- |
| `ExecutionLearningLedger` | `.zoeos_runtime/execution_learning.jsonl`, or the existing `ZOEOS_EXECUTION_LEDGER` setting | Recorded failed/blocked skill executions produce bounded investigation candidates. |
| `VerifiedOutcomeJournal` | `.zoeos_runtime/verified_development_outcomes.jsonl`, or `ZOEOS_EVOLUTION_OUTCOMES` | Matching development successes/failures adjust a candidate's score. |
| `EvolutionJournal` | `.zoeos_runtime/evolution/evolution-journal.json` | CI outcomes imported by the host synchronizer adjust ranking; earlier journal entries retain their confidence history. |

The existing runtime records connected skill executions. The host also imports
completed GitHub runtime validations for explicitly tracked development changes.
The earlier `make_outcome_evidence` / `VerifiedOutcomeJournal.append_verified`
producer remains supported. CI imports use the persistent Evolution Journal
introduced on main by PR #332; they are not copied into the older journal.
There is no chat endpoint for writing outcomes or registering tracked changes.

Each evidence read produces a bounded snapshot. Evolution verifies its hash
chain, sequence and schema before consuming records. Development records are also
reconstructed into their original evidence schema, checked against their evidence
fingerprint, and checked for valid outcome/validation/authorization semantics.
Execution records must have consistent status, started/succeeded and readiness
flags. Identical attempt/execution IDs count once; conflicting repeats block the
request. Evolution's own suggestion receipts do not count as development success
or create further investigation candidates.

For the two JSONL journals, limits are 4 MiB and 4,096 records. The last 256 unique relevant
records are used from each source, with scanned/used counts returned explicitly.
The complete bounded chain is checked before applying this window. Exceeding a
limit blocks the request; archive/rotate journals through a trusted host process.
Records outside the window remain on disk. Corrupt history never silently falls
back to an apparently evidence-based proposal.

The persistent Evolution Journal retains its existing 256-record / 512-KiB limits
and confidence calibration (+0.05 for validated success, -0.10 for failure).
Those confidence values remain visible in structured status. The `propose` action's ranking
uses each CI outcome once through the bounded adjustment below; journal confidence
is not applied again. Older metadata-only entries remain readable and writable
through the trusted-host compatibility API, but lack the revision/authorization
bindings required for CI-backed ranking. No missing provenance is invented.

Journal updates are serialized across writers on Linux/macOS and atomically replace
the runtime file. Identical replays still succeed at capacity; new records require
host-managed archiving. Invalid JSON, duplicate keys, symlinks and nonregular files
are rejected. Adjacent `.lock` files coordinate writers and contain no learning data.

The maintained `skills/evolution/candidates.json` supplies at most 32 backlog
candidates; up to 32 skill investigations can be added. Without matching history,
Evolution identifies its recommendation as a backlog suggestion. Future work must
update this catalogue when an item is implemented.

The base score is:

`0.30*benefit + 0.25*confidence + 0.20*testability + 0.15*reversibility - 0.35*risk`

Matching development outcomes add
`clamp(0.04*successes - 0.06*failures, -0.20, 0.12)`.
Ties resolve deterministically by confidence then candidate ID. Only the exact
candidate key receives that adjustment. A failed runtime task increases the
priority of **investigating** its problem; a failed development attempt reduces
the score of **repeating that candidate**. These are distinct signals.

## Snapshot-bound preparation

The additive `prepare` action connects the p11 `SnapshotBoundProposalPreparer` to
the trusted host and owner-gated ChatBox. The existing `propose` and `status`
actions retain their outcome-scoring behaviour above.

Preparation uses the same bounded backlog and execution-diagnostic candidates,
but calibrates matching candidate confidence solely from a current, verified
`EvolutionLearningSnapshot`. It supplies no raw learned outcomes to the p11
preparer. Older metadata-only journal entries may influence that confidence;
the reply identifies them as advisory history, not proof of a passed CI run.
Legacy development outcomes remain available through `propose` and `status`.

The host checks that its evidence summary matches the captured journal
fingerprint, invokes p11's freshness check, rechecks the scoped source files, and
calls `verify_current()` on the completed preparation before returning it.
Corruption, a changed journal, altered preparation, or source drift blocks the
request and requires fresh preparation. Repeated requests create ordinary skill
receipts but never append learning outcomes or apply source changes. A failed CI
sync is reported; current local history does not imply that GitHub is up to date.

The receipt carries both `proposal` and its complete `preparation`, including
snapshot, journal and preparation fingerprints and `preparation_verification`.
These are integrity checks, not authentication of arbitrary caller-created data.
Chat accepts only the action; it cannot provide evidence or paths. Source
provenance now also covers the snapshot implementation, p11 preparer and host
adapter. It describes those files, not an assertion that the working tree is HEAD.

Preparation uses the distinct `host_verified_learning_snapshot` source kind.
The legacy proposal entry point rejects both the full preparation and a nested
proposal separated from it. The separate Zoeevolution prepared executor adapter
below retains the envelope, revalidates current host history, and preserves owner
approval, tests and exact source/commit binding. Preparation itself adds no
execution, source-edit, memory-write, Git, merge, deployment or promotion authority.

### Prepared executor handoff (Zoeevolution)

The trusted host can pass the complete `result["preparation"]` from `prepare` to
`ZoeCodeHost.preview_prepared_evolution`. The host supplies a reviewed mapping
from every selected proposal requirement to existing executable test IDs:

```python
from zoeos_integration.zoecode_host import ZoeCodeHost

host = ZoeCodeHost(project_root, required_test_bindings=host_reviewed_test_bindings)
preview = host.preview_prepared_evolution(
    retained_preparation, repository="kalitgirl/ZoeOS", declared_paths=reviewed_paths,
)
# Present the retained diff, tests and provenance for the existing owner approval.
result = host.apply(preview["request_id"], confirmed=owner_confirmed)
# Only an awaiting_candidate_commit result can proceed to the existing
# register_evolution_change hook after a separately authorized commit operation.
```

Each mapping value is a nonempty list of trusted test IDs. The complete selected
mapping is retained with the preparation, repository, baseline and registry
fingerprint. Missing requirements, unknown IDs and omitted mapped tests block the
handoff. Extra model-selected tests must also come from the trusted registry.
The host must review what those tests actually prove: the adapter cannot infer
semantic test coverage. The bundled `python_compile` test alone does not satisfy
the catalogue's promised behaviour regressions. Those candidates remain blocked
until their real tests and host mappings are configured; mappings are never
accepted from chat or model output.

Before and after model preview, and immediately before owner-approved apply,
the host verifies the preparation against its own current journal, reconstructs
it from the current host catalogue and evidence, and compares the exact
`CONTEXT_PATHS` snapshot. The existing clean repository, baseline, index,
file-mode and runtime registry checks still apply. The preview request identity
binds the preparation, and the host's executor extends its existing signed
approval material with the complete prepared binding. A detached proposal cannot
be substituted. These fingerprints provide integrity, not proof that arbitrary
caller-created data originated from the host; this remains a trusted Python API.

Apply acquires locks in host, executor-handoff, then journal order. The journal
lock uses the same sibling lock file as existing journal writers and has a
two-second acquisition timeout. The host holds it through final freshness checks,
staged validation and application, so CI learning cannot change the journal in
that interval. Provenance is checked again after staging cleanup, at the live
repository's unchanged-source check before the commit/rollback block. A rejected
check cannot write approved edits or compensating rollback bytes. Selected tests
have a combined timeout budget of 600 seconds. A busy journal blocks the attempt
rather than waiting indefinitely. No journal
append is called from inside that critical section.

The full preparation is bounded to 512 KiB. Prepared bindings use the explicit
`zoeos.evolution-prepared-executor-binding.v1` discriminator inside the existing
handoff store; legacy records keep their original format. The four-MiB store and
32-record limits still apply, and capacity is checked before source mutation.
Historical records are replay-verified when read and registered, without requiring
the original source or journal to remain current after the approved edit. Exact
candidate parent/tree/mode and durable execution receipt checks remain unchanged.

No new ChatBox apply action, HTTP evidence endpoint, automatic Git operation,
learning outcome or self-approval is introduced. A persistence failure after an
actual apply retains its truthful `applied` result and blocks registration;
do not retry the source edit. To roll back this adapter, disable the prepared
entry point and retain its handoff evidence alongside the legacy records.

## Automatic CI learning

The server starts a separate background synchronizer at launch and checks every
five minutes. With no tracking configuration, it performs no network requests or
writes. Chat requests read persisted evidence and never wait for a GitHub request.
`Review your development progress` and the owner-gated health endpoint report
whether sync is configured, ready or failing. A failed fetch retains prior verified
history and reports the failure rather than claiming the evidence is up to date.

A trusted development host registers a retained, replay-verifiable proposal after
it knows the exact candidate commit and the development authorization decision:

```python
from skills.evolution.ci_learning import register_change

register_change(
    project_root, retained_proposal,
    repository="kalitgirl/ZoeOS",
    baseline_commit_sha=retained_baseline_sha,
    candidate_head_sha=retained_candidate_sha,
    autonomy_decision=retained_authorization_decision,  # "allow" or "reject"
)
```

Registration writes `.zoeos_runtime/evolution/ci-tracked-changes.json`. It binds the
selected candidate, proposal fingerprint, initial confidence, baseline, candidate
head and authorization decision. Re-registering an identical binding is harmless;
changing the binding for the same candidate commit is rejected. Up to 32 revisions
may be tracked. The approved ZoeCode host now connects to this hook through the
bounded executor handoff below. Tracking is not inferred from chat text, branch
names, commits, or arbitrary successful workflows. The direct trusted-host API
above retains its existing contract, including rejected development outcomes.

### Approved executor handoff

`ZoeCodeHost.preview_evolution` retains a schema-2 proposal alongside the normal
ZoeCode preview. It replays the proposal, compares its scoped source snapshot with
the current source, verifies the configured repository against Git's `origin`,
and retains the full baseline commit. The working tree and index must match that
baseline; untracked, non-ignored source, symlinks, submodules and partial clones
are rejected. Git inspection is local and read-only, with bounded output/time and
ambient Git directory/index overrides removed.

```python
# Trusted development host only; these are not HTTP or ChatBox actions.
preview = zoecode_host.preview_evolution(
    retained_proposal, repository="kalitgirl/ZoeOS", declared_paths=reviewed_paths,
)
# Display this preview's diff and tests, then obtain the existing owner approval.
result = zoecode_host.apply(preview["request_id"], confirmed=owner_confirmed)
# Require result["evolution_registration"]["state"] == "awaiting_candidate_commit".

# The separately authorized host Git operation creates the candidate commit.
# Pass its retained full SHA; the registration method performs no Git writes.
target = zoecode_host.register_evolution_change(
    preview["request_id"], candidate_head_sha=retained_candidate_sha,
)
```

`apply` uses the existing short-lived, signed, single-use approval and staged
executor. It checks the baseline and source again before mutation. Registration
requires a successful persisted ZoeCode receipt, every declared staged test to
have passed, and the actual applied bytes to match the reviewed edits. The host
derives `allow` from this completed approval path; callers cannot supply a decision
or receipt to `register_evolution_change`. Rejected, expired, failed, incomplete
and ordinary unbound coding executions cannot register through this adapter.
The staged tests are those in the trusted execution registry; their success is
not a claim that every proposal requirement or release gate has been satisfied.
The host fingerprints the loaded ZoeCode source, version pointer and trusted test
registry. Changes require a process restart before another preview or apply;
health reports the stale runtime explicitly. Loaded modules are isolated by project
path, so one project's cached executor cannot silently run for another project.
Ordinary and Evolution-bound host applies share the same OS file lock across host processes for
workspace execution and receipt persistence, including registration's receipt reads.

The handoff at `.zoeos_runtime/evolution/executor-handoffs.json` retains the
proposal, repository, baseline, expected whole-tree digest, approval digest and
existing execution receipt. It stores no edit content, raw edit paths, prompts,
approval credentials or test output, and is not another learning journal.
It permits at most 32 handoffs, 4 MiB total and 256 KiB per proposal. Source
inspection permits at most 5,000 files / 100 MB; Git reads have a 10-second timeout
and a 4-MiB response limit. Writes use the existing process lock and atomic store.
Corrupt, oversized or symlinked state fails closed. The host owns this state;
fingerprints do not authenticate arbitrary caller-created evidence.

The supplied candidate must be an existing full 40-hex commit, with exactly one
parent equal to the retained baseline and a complete tree matching the approved
edits, including file modes. Extra changes, different contents and merge commits
are rejected. The original execution receipt must still be present in its valid
bounded ledger. The current branch tip is not used as the candidate identity.
Git commits, pushes, merges, deployment and promotion remain separately authorized.
For PR CI learning, the retained baseline must also match the run's recorded PR
base, as required by the existing importer. This bridge does not relax that check
for a branch containing additional commits or a changed PR base.

The host reserves the exact candidate before calling `register_change`. A restart
or interrupted tracking write can retry that same request ID and SHA without
executing again; a different commit cannot replace the reservation, even if its
tree is identical. Identical registration also works at capacity. Archiving is a
trusted-host operation. No HTTP endpoint, ChatBox action, background Git writer or
automatic self-approval has been added.

If handoff persistence fails after a successful apply, the result remains truthful:
`applied` is true and `evolution_registration.state` is `retention_failed`. Do not
repeat the apply or assume rollback. Such a run has no registrable handoff and
requires host investigation. A crash before durable handoff completion similarly
grants no registration authority. Pending, unapproved previews remain ephemeral.
Receipt-write failures also preserve the actual execution result and report
`receipt.state = "retention_failed"`; no handoff is created without a receipt.
The coding UI warns that files were applied but the record could not be saved and
disables replay. Failed staged tests continue to report no applied changes even
if saving their failure receipt also fails.

For private repositories, configure the host with `ZOEOS_GITHUB_TOKEN` (or its
existing `GITHUB_TOKEN`) with read access to Actions. The app does not receive this
chat's GitHub connection automatically. No token is written to tracking files,
outcome records or messages. Public repositories may work without a token.

The importer performs bounded HTTPS GET requests to `api.github.com`, rejects
redirects, and consumes only the `ZoeOS runtime validation` workflow at
`.github/workflows/zoeos-v081-avatar.yml`. It checks repository and head-repository
identity, exact candidate head, run ID/attempt and supported event. Pull-request
runs additionally require their recorded base/head binding to match the retained
baseline/candidate commits. Push runs bind the candidate head; their baseline is
the separately retained host binding. Fork runs and `pull_request_target` are not
accepted. Other workflow results do not affect ranking.

Each sync reads at most 100 listed runs per tracked revision, at most 10 attempts
per runtime run, and 2 MiB per API response. Exceeding a bound reports an error;
the importer does not silently truncate history. Each HTTP request has a 10-second
timeout. A sync cycle has a 64-request budget and stops
starting requests after 60 seconds (an in-flight request can take its remaining
timeout). If those bounds are exceeded, reduce/archive tracked revisions rather
than assuming a partial scan is complete. Historical rerun attempts are fetched
explicitly, so a later pass does not erase an earlier failure. Completed success,
failure and timeout are learning
events. Cancelled, skipped, neutral, action-required, stale and unfinished runs
are neutral. A successful validation with retained authorization `reject` remains
a failed development outcome. A CI result grants no execution authority.

CI entries retain run identity, conclusion, repository, workflow, proposal and
commit bindings. An exact `(repository, run ID, attempt)` replay counts once;
a contradictory result blocks ingestion. A capacity or storage error can leave an
already-imported valid prefix; retry is safe because each record is idempotent.
The importer records no rollback or deployment action. The resulting commit field
identifies the tested candidate, not a merged or deployed version.

GitHub results establish what that workflow reported. Pull-request CI commonly
tests a synthetic merge with its recorded base; this is not a claim of standalone
candidate checkout, source attestation, test completeness, or package-release
verification. Those gates remain separate. Network and persistence belong to the
host synchronizer, outside the read-only Evolution ChatBox binding.

## Proposal contract

The proposal actions of `skills.evolution.runner:main` accept `action`, `observations`,
`candidates`, `component_version`, and `proposal`. The historical aliases
`verified_outcomes`, `improvement_candidates`, and `proposal_for_verification`
remain accepted; contradictory aliases fail. Caller-supplied observations are
bound to the proposal but do not become trusted learning evidence, regardless of
the legacy alias's name.

The `journal_status` and `journal_append` actions from main remain available to
trusted programmatic hosts at the original fixed runtime path. They are not
ChatBox actions and do not authenticate arbitrary outcome claims. Their documented
arguments appear in the manifest; callers must supply independently retained
evidence. Automated CI ingestion uses the stricter adapter described above.

Schema-2 proposals retain the normalized candidate inputs, exact observations,
validated development outcomes, ranked candidates, scoped source hashes and
consumed journal record hashes. Verification reconstructs the proposal and checks
all derived scores, winner, learning summary and authority flags. Invalid types,
non-finite scores, missing tests, missing rollback and protected-invariant changes
are rejected. Schema-1 artifacts remain checkable with stricter candidate and
score validation, but lack schema-2's replayable inputs.

A fingerprint proves internal consistency, not producer authenticity, truth of a
reported test run, or permission to execute. The host-owned journal paths are the
source boundary. The recorded source snapshot covers the listed Evolution inputs
and shared modules, not the complete repository HEAD. Historical development
records retain their own baseline and resulting commit identities.

Every proposal remains advisory. The host importer reads GitHub and writes
runtime state only. Evolution's ChatBox binding performs no code edits, process
execution, Git operations, merges or release promotion. The separate approved
ZoeCode executor retains its existing owner approval and staged test requirements;
its new registration bridge additionally verifies source and commit identity. This
release does not provide background self-modification, training of model weights,
or deployment to an already-installed iPhone/iPad app.

## Validation

The normal runtime workflow explicitly runs:

```sh
python tests/smoke_test_evolution_skill_v001.py
python -m unittest discover -s tests -p 'test_evolution*.py' -v
```

Coverage includes real loopback HTTP/ChatBox requests, the existing owner-session
and permission gates, empty history, runtime failures, development-driven ranking,
duplicate/conflicting evidence, corruption, journal bounds, provenance changes,
restart continuity, input aliases, rehashed semantic tampering and absence of
repository/network actions. Fixtures use the existing journal writers; no model
backend or external service is needed.

CI tests additionally cover registration, exact commit/workflow/repository binding,
reruns, neutral conclusions, duplicate and conflicting imports, concurrent journal
writers, capacity replay, network errors, HTTP bounds and background lifecycle.
Transport fixtures are isolated; checking an actual private GitHub host connection
requires that host's read credential and is a separate deployment check.

`tests/test_evolution_executor.py` uses the real approved executor and temporary
Git repositories to cover successful apply/commit/restart/CI learning, withheld
and invalid approval, failed/incomplete tests, stale source and baselines, index
changes, extra files, exact parent/tree/mode checks, receipt integrity, bounded
storage, interrupted registration and replay. HTTP tests also confirm that the
trusted executor entry points are not exposed as routes or chat actions.
