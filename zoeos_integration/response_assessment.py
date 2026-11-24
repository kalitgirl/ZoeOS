"""Deterministic advisory checks for ordinary model replies, not a fact checker."""
import re
from .contextual_reasoning import validated

MAX_REPLY = 24000
ACTION = re.compile(r"I (?:have )?(?:ran|run|executed|completed|deployed|merged|sent|uploaded|downloaded|deleted|modified|updated|created|tested|verified|checked) (?:the |your )?(?:tests?|files?|code|repository|branch|pull request|deployment|email|message|task|build|workflow|application|website)(?: successfully)?[.!]", re.I)
OBJECTIVE = re.compile(r"Objective ([a-z][a-z0-9_-]{0,31}) is (complete|completed|cancelled|ready for review)[.!]", re.I)
WARNING = {
    'possible_unverified_action_claim': 'This model reply contains an action claim without a corresponding execution receipt.',
    'possible_objective_conflict': 'This model reply may conflict with the saved objective status.',
}
GUIDANCE = ("Distinguish plans, assumptions and owner-reported information from verified results. "
            "Do not claim you performed an external action from ordinary conversation alone. "
            "If evidence is insufficient, say what is missing rather than inventing a result.")


def assess(message, objectives=None):
    """Inspect narrow, explicit sentence patterns; never establish factual accuracy."""
    issues = []
    if not isinstance(message, str) or not message.strip():
        issues.append('empty_response')
    elif len(message) > MAX_REPLY:
        issues.append('assessment_limit')
    else:
        # Entire sentences only; skip fenced blocks and quoted/example lines.
        evidence = validated(objectives)
        states = {r['id']:r['state'] for r in evidence['objectives']} if evidence else {}
        in_fence = False
        for line in message.splitlines():
            line = line.strip()
            if line.startswith('```') or line.startswith('~~~'):
                in_fence = not in_fence
                continue
            if in_fence or line.startswith(('>', '"', "'", '“', '‘', '`')):
                continue
            for sentence in re.split(r'(?<=[.!?])\s+', line):
                if ACTION.fullmatch(sentence) and 'possible_unverified_action_claim' not in issues:
                    issues.append('possible_unverified_action_claim')
                match = OBJECTIVE.fullmatch(sentence)
                if match:
                    key, claim = match[1].lower(), match[2].lower()
                    expected = ('owner_completed' if claim in ('complete','completed') else
                                'owner_cancelled' if claim=='cancelled' else 'ready_for_review')
                    if key in states and states[key] != expected and 'possible_objective_conflict' not in issues:
                        issues.append('possible_objective_conflict')
    return {'status':'review_needed' if issues else 'no_findings', 'issues':issues,
            'factual_accuracy_verified':False, 'execution_authorized':False}


def review_message(message, assessment):
    """Preserve original text; warn explicitly rather than silently editing claims."""
    if 'empty_response' in assessment['issues']:
        return 'The cognitive provider returned no usable reply.'
    notices = [WARNING[code] for code in assessment['issues'] if code in WARNING]
    if notices:
        return 'Review needed: ' + ' '.join(notices) + '\n\n' + message
    return message
