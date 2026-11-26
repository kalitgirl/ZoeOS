"""Optional local semantic recall; no persistent vector cache."""
from .memory_embeddings import cosine


def semantic_recall(memory, encoder, query, *, limit=6, threshold=0.65):
    if not isinstance(query, str) or not query.strip() or len(query)>4000:
        raise ValueError("invalid_query")
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError("invalid_limit")
    if not 0 <= threshold <= 1:
        raise ValueError("invalid_threshold")
    snapshot = memory.inventory()
    def active_texts(state):
        return [r["text"] for r in state["facts"]] + [
            r["user"] + "\n" + r["assistant"] for r in state["turns"]]
    retain = getattr(encoder, "retain", None)
    if callable(retain):
        retain(active_texts(snapshot))
    vector = encoder.encode(query)
    ranked = []
    for kind, records in (("fact", snapshot["facts"][:256]),
                          ("turn", snapshot["turns"][-96:])):
        for record in records:
            text = record["text"] if kind == "fact" else record["user"] + "\n" + record["assistant"]
            score = cosine(vector, encoder.encode(text))
            if score >= threshold:
                ranked.append((score, kind, record))
    ranked.sort(key=lambda item: item[0], reverse=True)
    # Recheck active IDs so expired or forgotten records are not returned.
    active = memory.inventory()
    if callable(retain):
        retain(active_texts(active))
    current = {(kind, r["id"]): r for kind, records in
               (("fact", active["facts"]), ("turn", active["turns"])) for r in records}
    return [{"kind": kind, "score": score, "record": record}
            for score, kind, record in ranked if current.get((kind, record["id"])) == record][:limit]
