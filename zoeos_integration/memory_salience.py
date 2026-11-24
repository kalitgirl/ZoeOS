"""Local contextual salience signals; not emotion recognition or fact verification."""
import re

GOAL = re.compile(r"^my (?:goal|priority) is (?:to )?(.+)$", re.I)
COMMITMENT = re.compile(r"^i (?:have committed to|have decided to|plan to) (.+)$", re.I)
MILESTONE = re.compile(r"^i (?:completed|finished|achieved|launched|passed) (.+)$", re.I)
SIGNIFICANCE = re.compile(r"^(?:this is important to me|this matters to me)\s*:\s*(.+)$", re.I)
UNCERTAIN = re.compile(r"\b(?:maybe|perhaps|hypothetically|pretend|imagine|if|might)\b", re.I)


def classify(text):
    """Return a conservative salience assessment for a short owner statement."""
    if not isinstance(text, str) or not text or len(text)>500 or "\n" in text or "?" in text:
        return None
    text = text.strip()
    if UNCERTAIN.search(text):
        return None
    for pattern, kind, score in (
        (SIGNIFICANCE, "user_marked_significant", 80),
        (GOAL, "stated_goal", 70),
        (COMMITMENT, "stated_intention", 65),
        (MILESTONE, "reported_milestone", 70),
    ):
        match = pattern.fullmatch(text)
        if match and len(match[1].strip(" .!")) >= 3:
            return {"kind":kind,"score":score,"source":"owner_text","verified":False}
    return None


def salience(text, importance, count, days):
    context = classify(text)
    if context is None:
        context = {"kind":"preference_or_explicit_note",
                   "score":75 if importance==3 else 45,
                   "source":"owner_text","verified":False}
    context["score"] = min(100, context["score"] + min(20, 5*max(0,count-1)) + min(10, 5*max(0,len(days)-1)))
    return context
