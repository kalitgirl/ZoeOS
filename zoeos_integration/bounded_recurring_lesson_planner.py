from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re

class BoundedRecurringLessonPlannerError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v):
    return hashlib.sha256(v).hexdigest()

class BoundedRecurringLessonPlanner:
    """
    Convert a sealed v1.03 learning-ledger summary into a bounded set of
    reviewable regression proposals. Proposals are advisory and non-executable.
    """
    FAILURE_PREFIX="validated_self_change_failed:"

    def __init__(self, *, max_proposals=5, minimum_recurrence=2):
        max_proposals=int(max_proposals)
        minimum_recurrence=int(minimum_recurrence)
        if max_proposals < 1 or max_proposals > 20:
            raise BoundedRecurringLessonPlannerError("max_proposals_must_be_between_1_and_20")
        if minimum_recurrence < 2 or minimum_recurrence > 100:
            raise BoundedRecurringLessonPlannerError("minimum_recurrence_must_be_between_2_and_100")
        self.max_proposals=max_proposals
        self.minimum_recurrence=minimum_recurrence

    @staticmethod
    def verify_summary(summary):
        s=dict(summary or {}); reasons=[]
        fp=str(s.get("summary_fingerprint") or "")
        material=dict(s); material.pop("summary_fingerprint",None)
        if s.get("schema_version")!=1: reasons.append("summary_schema_version")
        if len(fp)!=64: reasons.append("summary_fingerprint_missing")
        elif _sha(_c(material))!=fp: reasons.append("summary_fingerprint_mismatch")
        if s.get("dedupe_contract")!="dedupe_key": reasons.append("dedupe_contract_required")
        if s.get("eviction_policy")!="none_fail_closed_at_capacity": reasons.append("fail_closed_eviction_policy_required")
        if s.get("replays_increase_recurrence") is not False: reasons.append("replay_recurrence_policy_must_be_false")
        if s.get("next_safe_actions_are_advisory_only") is not True: reasons.append("next_safe_actions_must_be_advisory")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        if int(s.get("unique_event_count") or 0)<0: reasons.append("unique_event_count_invalid")
        if int(s.get("remaining_capacity") or 0)<0: reasons.append("remaining_capacity_invalid")
        seen=set()
        for row in s.get("recurring_lessons") or []:
            item=dict(row or {}); lesson=str(item.get("lesson_key") or "")
            if not lesson: reasons.append("recurring_lesson_key_required"); continue
            if lesson in seen: reasons.append("duplicate_recurring_lesson:"+lesson)
            seen.add(lesson)
            if int(item.get("distinct_event_count") or 0)<2: reasons.append("recurring_lesson_below_two:"+lesson)
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def _test_ids(lesson_key):
        if not lesson_key.startswith(BoundedRecurringLessonPlanner.FAILURE_PREFIX):
            return ()
        suffix=lesson_key[len(BoundedRecurringLessonPlanner.FAILURE_PREFIX):]
        raw=[x.strip() for x in suffix.split(",") if x.strip()]
        safe=[]
        for test_id in raw:
            if not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,120}",test_id):
                raise BoundedRecurringLessonPlannerError("unsafe_test_id:"+test_id)
            if test_id not in safe: safe.append(test_id)
        return tuple(safe)

    def propose(self, summary, *, component_version):
        s=dict(summary or {})
        verification=self.verify_summary(s)
        reasons=list(verification.reasons)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if reasons: raise BoundedRecurringLessonPlannerError("|".join(dict.fromkeys(reasons)))

        candidates=[]
        for row in s.get("recurring_lessons") or []:
            item=dict(row or {})
            lesson=str(item.get("lesson_key") or "")
            count=int(item.get("distinct_event_count") or 0)
            if item.get("outcome")!="validation_failure":
                continue
            if count < self.minimum_recurrence:
                continue
            tests=self._test_ids(lesson)
            if not tests:
                continue
            material={"summary_fingerprint":s["summary_fingerprint"],"lesson_key":lesson,"distinct_event_count":count,"focus_test_ids":list(tests)}
            candidates.append({
                "proposal_id":"regression-"+_sha(_c(material))[:16],
                "proposal_kind":"review_regression_for_recurring_validation_failure",
                "source":"bounded_v103_recurring_lesson_summary",
                "summary_fingerprint":s["summary_fingerprint"],
                "lesson_key":lesson,
                "distinct_event_count":count,
                "focus_test_ids":list(tests),
                "score":min(100,50+10*count),
                "required_review":True,
                "advisory_only":True,
                "executable":False,
            })
        candidates.sort(key=lambda x:(-x["distinct_event_count"],x["lesson_key"],x["proposal_id"]))
        selected=candidates[:self.max_proposals]
        result={
            "schema_version":1,
            "component_version":str(component_version),
            "summary_fingerprint":s["summary_fingerprint"],
            "minimum_recurrence":self.minimum_recurrence,
            "max_proposals":self.max_proposals,
            "candidate_count":len(candidates),
            "proposal_count":len(selected),
            "proposals":selected,
            "ignored_success_lessons":True,
            "replay_recurrence_inherited_as_false":True,
            "required_review":True,
            "advisory_only":True,
            "execution_authority":False,
            "staging_authority":False,
            "push_authority":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
        result["planner_fingerprint"]=_sha(_c(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        fp=str(r.get("planner_fingerprint") or ""); m=dict(r); m.pop("planner_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("planner_fingerprint_missing")
        elif _sha(_c(m))!=fp: reasons.append("planner_fingerprint_mismatch")
        if r.get("ignored_success_lessons") is not True: reasons.append("success_lessons_must_be_ignored")
        if r.get("replay_recurrence_inherited_as_false") is not True: reasons.append("replay_recurrence_contract_required")
        if r.get("required_review") is not True: reasons.append("required_review_must_be_true")
        if r.get("advisory_only") is not True: reasons.append("advisory_only_must_be_true")
        proposals=list(r.get("proposals") or [])
        if len(proposals)!=int(r.get("proposal_count") or 0): reasons.append("proposal_count_mismatch")
        if len(proposals)>int(r.get("max_proposals") or 0): reasons.append("proposal_bound_exceeded")
        ids=set()
        for p in proposals:
            item=dict(p or {}); pid=str(item.get("proposal_id") or "")
            if not pid: reasons.append("proposal_id_required")
            if pid in ids: reasons.append("duplicate_proposal_id:"+pid)
            ids.add(pid)
            if item.get("required_review") is not True: reasons.append("proposal_review_required:"+pid)
            if item.get("advisory_only") is not True: reasons.append("proposal_advisory_only_required:"+pid)
            if item.get("executable") is not False: reasons.append("proposal_executable_must_be_false:"+pid)
            if int(item.get("distinct_event_count") or 0)<int(r.get("minimum_recurrence") or 2): reasons.append("proposal_recurrence_below_threshold:"+pid)
            if not item.get("focus_test_ids"): reasons.append("proposal_focus_test_ids_required:"+pid)
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
