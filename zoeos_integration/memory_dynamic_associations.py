"""Derived co-occurrence associations, not verified relationships or facts."""
from collections import Counter
from itertools import combinations
from .conversation_memory import words


def associations(memory, query, *, limit=8):
    if not isinstance(query, str) or not query.strip() or len(query)>4000:
        raise ValueError("invalid_query")
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError("invalid_limit")
    snapshot = memory.inventory()
    edges = Counter()
    evidence = set()
    for turn in snapshot["turns"][-96:]:
        # Deduplicate identical concept sets within a UTC day.
        tokens = tuple(sorted(w for w in words(turn["user"]) if len(w)>=3)[:24])
        day = int(turn["at"] // 86400)
        key = (day, tokens)
        if key in evidence:
            continue
        evidence.add(key)
        edges.update(combinations(tokens, 2))
    seeds = words(query)
    ranked = Counter()
    for (a,b), count in edges.items():
        if count < 2:
            continue
        if a in seeds and b not in seeds:
            ranked[b] += count
        if b in seeds and a not in seeds:
            ranked[a] += count
    return [{"term": term, "support": support, "source": "user_cooccurrence"}
            for term,support in sorted(ranked.items(), key=lambda x:(-x[1],x[0]))[:limit]]
