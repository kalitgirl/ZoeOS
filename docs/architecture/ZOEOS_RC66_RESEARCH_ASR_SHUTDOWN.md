# RC66 — application-level research ASR shutdown

The visual shell's existing main() finally block now calls
shutdown_application before restoring its previous SIGTERM handler.
The helper seals the runtime against new research host attachment,
then asks an existing owned ResearchHost to detach outside runtime._lock.
An ownership slot still present after detach is an incomplete cleanup,
not success. Exceptions are propagated; explicit retry is possible on
the same runtime. Other registered shutdown callbacks are attempted
in their original order via ExitStack, even if an earlier callback
fails. Multiple failures can be chained; no automatic retry is claimed.

ResearchHost.attach rejects attachment once shutdown is sealed. Default
startup is unchanged: no supervisor or model is created automatically.
No public endpoint, live ASR routing or conversation memory changes.

Executed five focused local tests using a minimal runtime and mocked
host: unattached/repeated shutdown, detach outside the lock, incomplete
cleanup and retry, failed research cleanup with later callbacks, and
failure in another callback. All 5 passed in 0.001s. Tested Git blobs
matched the committed source and tests:
- e43d73a4c7bc9b3ab25f73b7002b66824078b3ef research_asr_shutdown.py
- 4603955051a050e55f6eab14f2b30c1afb65e358 test_research_asr_shutdown.py
The server and host changes were inspected after committing but not
executed. No new spawned-worker test, full runtime/server startup or
signal integration, full-suite rerun, actual model inference or hosted
CI verification. Shutdown before entering the existing main() try,
unattached/manual handoffs, forced process kill, concurrent detach
completion and child descendants are not covered by this helper.

No new dependencies, weights, paid services, production activation or
merge. Next: actual server lifecycle and shutdown fault tests, then
provision trusted native/ONNX assets for genuine offline inference.
