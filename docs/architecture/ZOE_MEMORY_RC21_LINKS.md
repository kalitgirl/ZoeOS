# ZoeMemory RC21 — explicit contextual retrieval associations

The branch already contains optional unified memory with lexical/semantic
rank fusion and derived co-occurrence suggestions. RC21 complements that
architecture with explicit owner-selected retrieval links between existing
saved fact records. It does not assert that two people, projects or
events are factually related, infer causation or create task dependencies.

Enable the existing local conversation memory option. ChatBox commands:
- /memory list (identify active saved fact IDs)
- /memory link ID ID CONFIRM
- /memory links
- /memory unlink ID ID CONFIRM

Links are undirected, unique and stored as canonical pairs of existing
fact IDs, not copied statements. Maximum 128 edges and eight neighbours
per fact. Existing lexical or optional unified memory recall supplies
seeds; up to two related notes are appended, within the existing six-fact
limit. Direct results retain priority. No transitive traversal, automatic
edge inference, model-generated edges, new facts or reinforcement.
Returned records must match the current active memory snapshot. The
additional notes carry an owner_linked_note retrieval marker. The local
recall UI and model instructions distinguish retrieval associations from
verified relationships. The existing memory-model-context opt-in still
controls forwarding to the configured cognitive provider.

The private memory file stores links using the existing atomic writer.
Forgetting, expiry, fact eviction and supersession remove dangling
links; clearing memory removes the graph. Unlinking does not delete the
underlying notes or current dialogue. Previously sent or in-flight
context is not retroactively revoked. No new permission or execution
authority. Limits are engineering defaults.

## Executed validation

Staged RC20 source subset with RC21 memory changes:
- Python: 159 passed, including 10 new real-memory tests.
- Node: 45 passed.
- Total: 204 passed, no failures/skips.

Exact local Git blob hashes verified:
- zoeos_integration/memory_links.py: f8ab9a7c9c5cbb3f3a77d01a8c06f873c1443ae5
- zoeos_integration/conversation_memory.py: a71b7984b365365aa3cf1b1dc06328ffe6618aa8
- tests/test_memory_links.py: bb332cf3a0c826e82a1d2ce91b7f26dca41b819c

Run python -m unittest discover -s tests -p test_memory_links.py -v
for the new tests. The staged subset is not a complete checkout and
does not include the newly discovered unified-memory controller's full
test suite. Runtime command dispatch, optional semantic integration,
provider responses and full CI were not executed locally. Prior
mocked tests and synthetic audio remain in the subset. No paid API,
additional dependency, deployment or merge.
