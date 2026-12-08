# ZoeMemory RC22 — retained episodic timeline

The existing memory_timeline module now produces a bounded report using
one active memory snapshot, distinguishing retained dialogue from the
last observed timestamp of a currently stored owner note. Use
/memory timeline DAYS [TOPIC] in the existing owner-authorized local
memory interface (1–180 days; default one day). The text report returns
up to eight items in each category; a truncation notice is emitted
when additional matches remain. Timestamps are UTC observation times,
not the date of an event described in a note.

Preference comparisons are intentionally conservative: use the existing
single-valued preference parser, one active saved value, and the most
recent strictly older matching owner statement within retained dialogue.
Report a difference only when the older observation is unambiguous.
No comparison is made from assistant assertions, equal-time observations
or expired dialogue. Repeating the current value can suppress an older
change because this is a comparison of the latest preceding statement,
not a complete change audit. No new history, retention tier, event
date inference, factual verification or autonomous action is introduced.
Forgetting and clearing remain effective under the existing memory policy.
The report is local and does not inject additional model context.

## Executed validation

Local staged RC21 subset plus RC22 timeline and tests:
169 Python and 45 Node tests passed (214 total); zero failures/skips.
Ten new tests exercise the actual private Memory store, timeline
filtering, expiry, deletion, timestamp ambiguity and preference comparisons.
Exact tested Git blob hashes:
- memory_timeline.py: e30790b4016052a4d069fbbedaa7052dbed0ef94
- test_memory_episodes.py: 1ebdee00ca5cbce00a71ed0aa7860ec3756f8ae2

Run python -m unittest discover -s tests -p test_memory_episodes.py -v
in the full repository. The staged regression suite includes previously
documented mocks and synthetic audio, not the entire repository.
The runtime command dispatch, optional semantic controller and live
provider remain untested in this run. No full CI success, deployment,
merge or new paid dependency is claimed.
