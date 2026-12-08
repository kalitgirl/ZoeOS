"""Conservative preview of explicit single-value preference corrections."""
from .conversation_memory import association, proposal


def preview(memory, statement):
    if not isinstance(statement, str) or len(statement) > 500:
        return None
    explicit = statement.lstrip().casefold().startswith(("actually", "correction"))
    candidate = proposal(statement)
    if not explicit or candidate is None:
        return None
    new_text, _ = candidate
    new_slot = association(new_text)
    if new_slot is None:
        return None
    facts = memory.inventory()["facts"]
    previous = []
    for fact in facts:
        old_slot = association(fact["text"])
        if old_slot and old_slot[0] == new_slot[0] and old_slot[1] != new_slot[1]:
            previous.append({"id": fact["id"], "text": fact["text"], "tier": fact["tier"]})
    if not previous:
        return None
    return {"kind": "explicit_preference_correction", "slot": new_slot[0],
            "previous": previous, "proposed": new_text,
            "requires_confirmation": True, "mutates_memory": False}
