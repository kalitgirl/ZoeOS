"""Host-scheduled cache warming; no autonomous thread or network activity."""
from time import monotonic


def prepare_slice(memory, encoder, *, max_items=4, budget_seconds=0.1, clock=monotonic):
    if type(max_items) is not int or not 1 <= max_items <= 16:
        raise ValueError("invalid_item_budget")
    if not 0 < budget_seconds <= 1:
        raise ValueError("invalid_time_budget")
    start = clock()
    state = memory.inventory()
    texts = list(dict.fromkeys([r["text"] for r in state["facts"]] +
        [r["user"] + "\n" + r["assistant"] for r in state["turns"]]))
    encoder.retain(texts)
    prepared = 0
    for text in texts:
        if prepared >= max_items or clock() - start >= budget_seconds:
            break
        if encoder.contains(text):
            continue
        encoder.encode(text)
        prepared += 1
    current = memory.inventory()
    encoder.retain([r["text"] for r in current["facts"]] +
        [r["user"] + "\n" + r["assistant"] for r in current["turns"]])
    return {"prepared": prepared, "elapsed_seconds": clock()-start}
