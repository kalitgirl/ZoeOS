import copy
import hashlib
import json

from zoeos_integration.resume_stage_dispatch_packet import (
    ResumeStageDispatchPacketBuilder,
    ResumeStageDispatchPacketError,
)


def h(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()


def bundle(completed=1, next_order=2):
    value = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.41",
        "record_kind": "zoeos_resume_evidence_bundle",
        "source_plan_bound_resume_fingerprint": "1" * 64,
        "source_freshness_decision_fingerprint": "2" * 64,
        "source_cycle_plan_fingerprint": "3" * 64,
        "source_cycle_ledger_fingerprint": "4" * 64,
        "current_snapshot_fingerprint": "5" * 64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "completed_stage_count": completed,
        "next_stage_order": next_order,
        "next_stage_name": "prepare_bounded_candidates",
        "resume_ready": True,
        "required_next_action": "resume_exact_verified_stage",
        "evidence_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    value["resume_evidence_bundle_fingerprint"] = h(value)
    return value


builder = ResumeStageDispatchPacketBuilder()
checks = 0

good = bundle()
dispatch = builder.build(
    good,
    component_version="1.21.5.5.19.55.12.43",
)
assert builder.verify(dispatch)
checks += 1

skipped = bundle(completed=1, next_order=3)
try:
    builder.build(skipped, component_version="x")
    raise AssertionError("stage-skipping bundle accepted by builder")
except ResumeStageDispatchPacketError:
    checks += 1

negative_completed = bundle(completed=-1, next_order=0)
try:
    builder.build(negative_completed, component_version="x")
    raise AssertionError("negative completed-stage bundle accepted")
except ResumeStageDispatchPacketError:
    checks += 1

tampered = copy.deepcopy(good)
tampered["next_stage_order"] = 4
try:
    builder.build(tampered, component_version="x")
    raise AssertionError("tampered bundle accepted")
except ResumeStageDispatchPacketError:
    checks += 1

bad_dispatch = copy.deepcopy(dispatch)
bad_dispatch["completed_stage_count"] = -1
bad_dispatch["resume_stage_dispatch_fingerprint"] = h({
    k: v
    for k, v in bad_dispatch.items()
    if k != "resume_stage_dispatch_fingerprint"
})
assert not builder.verify(bad_dispatch)
checks += 1

unsafe = copy.deepcopy(dispatch)
unsafe["dispatch_requirements"]["do_not_execute_untrusted_commands"] = False
unsafe["resume_stage_dispatch_fingerprint"] = h({
    k: v
    for k, v in unsafe.items()
    if k != "resume_stage_dispatch_fingerprint"
})
assert not builder.verify(unsafe)
checks += 1

assert all(
    dispatch[key] is False
    for key in (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "project_command_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )
)
checks += 1

print(f"PASS: {checks} checks")
