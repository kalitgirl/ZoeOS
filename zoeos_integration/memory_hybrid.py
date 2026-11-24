"""Read-only rank fusion of lexical and optional local semantic recall."""
from .memory_semantic_index import semantic_recall


def hybrid_recall(memory, query, *, encoder=None, limit=6):
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError("invalid_limit")
    if not isinstance(query, str) or not query.strip() or len(query)>4000:
        raise ValueError("invalid_query")
    lexical = memory.recall(query, limit=24)
    scores = {}
    evidence = {}
    def add(kind, record, rank, weight):
        key = (kind, record["id"])
        if key in evidence and evidence[key] != record:
            evidence[key] = None
            return
        evidence[key] = record
        scores[key] = scores.get(key, 0.0) + weight / (20 + rank)
    for kind, records in (("fact", lexical["facts"]), ("turn", lexical["turns"])):
        for rank, record in enumerate(records, 1):
            add(kind, record, rank, 1.0)
    status = "disabled"
    if encoder is not None:
        try:
            semantic = semantic_recall(memory, encoder, query, limit=24)
            for rank, item in enumerate(semantic, 1):
                add(item["kind"], item["record"], rank, 0.8)
            status = "used"
        except Exception:
            status = "unavailable"
    active = memory.inventory()
    records = {(kind, r["id"]): r for kind, entries in
               (("fact", active["facts"]), ("turn", active["turns"])) for r in entries}
    keys = sorted((k for k in scores if k in records and records[k] == evidence[k]),
                  key=lambda k: (-scores[k], k))
    return {"semantic_status": status, "results": [
        {"kind": k[0], "record": records[k], "rank_score": scores[k]}
        for k in keys[:limit]]}
