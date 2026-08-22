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


def bundle():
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
        "completed_stage_count": 1,
        "next_stage_order": 2,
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

b = bundle()
dispatch = builder.build(
    b,
    component_version="1.21.5.5.19.55.12.42",
)
assert dispatch["stage_order"] == 2
assert dispatch["stage_name"] == "prepare_bounded_candidates"
checks += 1

assert builder.verify(dispatch)
checks += 1

assert dispatch["dispatch_requirements"]["record_stage_result_in_checkpoint_ledger"] is True
assert dispatch["dispatch_requirements"]["stop_cycle_on_stage_failure"] is True
checks += 1

tampered_bundle = copy.deepcopy(b)
tampered_bundle["next_stage_order"] = 3
try:
    builder.build(tampered_bundle, component_version="x")
    raise AssertionError("tampered resume bundle accepted")
except ResumeStageDispatchPacketError:
    checks += 1

blocked_bundle = copy.deepcopy(b)
blocked_bundle["resume_ready"] = False
blocked_bundle["required_next_action"] = "start_fresh_cycle_inspection"
blocked_bundle["resume_evidence_bundle_fingerprint"] = h({
    k: v
    for k, v in blocked_bundle.items()
    if k != "resume_evidence_bundle_fingerprint"
})
try:
    builder.build(blocked_bundle, component_version="x")
    raise AssertionError("blocked resume bundle accepted")
except ResumeStageDispatchPacketError:
    checks += 1

bad_dispatch = copy.deepcopy(dispatch)
bad_dispatch["stage_order"] = 3
bad_dispatch["resume_stage_dispatch_fingerprint"] = h({
    k: v
    for k, v in bad_dispatch.items()
    if k != "resume_stage_dispatch_fingerprint"
})
assert not builder.verify(bad_dispatch)
checks += 1

unsafe_dispatch = copy.deepcopy(dispatch)
unsafe_dispatch["dispatch_requirements"]["do_not_execute_untrusted_commands"] = False
unsafe_dispatch["resume_stage_dispatch_fingerprint"] = h({
    k: v
    for k, v in unsafe_dispatch.items()
    if k != "resume_stage_dispatch_fingerprint"
})
assert not builder.verify(unsafe_dispatch)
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
