"""Serve real UI assets for acceptance tests, without model/voice execution.

This helper is a test entry point only. It does not alter production routing,
print an owner-session token, or reuse a user's running server.
"""
import os
from pathlib import Path
import signal
import sys
from tempfile import TemporaryDirectory
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]


def main():
    sys.path.insert(0, str(ROOT))
    # Set before importing the server, whose providers initialize at import time.
    for name in ("OPENAI_API_KEY", "ZOEVOICEGEN_URL", "ZOEVOICEGEN_COMMAND"):
        os.environ[name] = ""
    os.environ["ZOEOS_LIVE_WEB_AVAILABLE"] = "false"
    with TemporaryDirectory(prefix="zoeos-browser-") as scratch:
        os.environ["ZOEOS_EXECUTION_LEDGER"] = str(Path(scratch) / "learning.jsonl")
        from zoeos_ui.server import ZoeHandler

        class AcceptanceHandler(ZoeHandler):
            def do_POST(self):
                if self.path != "/api/avatar/event":
                    self.send_error(405, "Acceptance server only accepts avatar events")
                    return
                super().do_POST()

        port = int(os.environ.get("ZOEOS_ACCEPTANCE_PORT", "8876"))
        server = ThreadingHTTPServer(("127.0.0.1", port), AcceptanceHandler)

        def stop(_signum, _frame):
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        try:
            print(f"ZoeOS acceptance UI: http://127.0.0.1:{port}", flush=True)
            server.serve_forever()
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
