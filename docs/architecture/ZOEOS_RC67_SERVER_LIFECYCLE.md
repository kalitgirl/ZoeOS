# RC67 — visual shell startup/shutdown boundary

Moves Voice Studio handler creation, HTTP server construction and
Evolution CI startup into the existing protected main() lifecycle.
Registers cleanup for each successfully returned resource while
preserving the previous cleanup order (research host, animation,
evolution, HTTP server, Voice Studio). Installs the existing SIGTERM
handler before Evolution startup, restores the prior handler even
when cleanup raises, and retains parent-lease behavior.

Seven focused tests passed locally in 0.020 seconds on Python 3.13.5.
The tests compile the extracted main() function into a fixture with
mocked service objects, and use the actual RC66 shutdown helper and
real OS SIGTERM delivery to the test process. They cover normal exit,
handler factory failure, HTTP bind failure, Evolution startup failure,
SIGTERM during startup and serving, and cleanup failure. A sentinel
signal handler makes regression failures safe for the test runner.
The final committed test blob matches the local file:
8658fe2e8cbb21cc03f6b819f87838d91b8122b7.
The RC66 shutdown helper blob also matches:
e43d73a4c7bc9b3ab25f73b7002b66824078b3ef.
The committed server main body was read back and inspected; the
local fixture contained only that function, not the full server file.

Limits: actual server imports, socket binding, native parent-lease
integration, real application startup, shutdown with attached real
worker, partially constructed resources inside failing factories,
signals before handler registration, and hosted CI remain unverified.
The real speech runtimes and weights remain absent locally; no
inference, quality or latency claim. No production routing, paid
services, dependencies, deployment or merge.
Next: trusted local model provisioning and independent RC58 smoke
execution, plus full application integration when available.
