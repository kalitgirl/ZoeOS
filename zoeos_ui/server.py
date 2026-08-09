from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .runtime import ZoeVisualRuntime

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
ASSETS = ROOT / "assets"
RUNTIME = ZoeVisualRuntime()
VERSION = "0.8.2"


def _json(handler: BaseHTTPRequestHandler, status: int, payload: dict):
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


class ZoeHandler(BaseHTTPRequestHandler):
    server_version = f"ZoeOS/{VERSION}"

    def log_message(self, fmt, *args):
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            return _json(self, 200, RUNTIME.snapshot())
        if parsed.path == "/api/avatar/capabilities":
            return _json(self, 200, {"ok": True, **RUNTIME.avatar.capabilities()})
        if parsed.path == "/api/health":
            return _json(self, 200, {"ok": True, "service": "zoeos-ui", "version": VERSION})
        if parsed.path == "/":
            return self._serve(WEB / "index.html")
        if parsed.path.startswith("/web/"):
            return self._serve(WEB / parsed.path.removeprefix("/web/"))
        if parsed.path.startswith("/assets/"):
            return self._serve(ASSETS / parsed.path.removeprefix("/assets/"))
        return _json(self, 404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 1_000_000)
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return _json(self, 400, {"ok": False, "error": "invalid_json"})

        if parsed.path == "/api/avatar/event":
            event_type = str(body.pop("event_type", "")).strip()
            if not event_type:
                return _json(self, 400, {"ok": False, "error": "event_type_required"})
            try:
                return _json(self, 200, RUNTIME.event(event_type, **body))
            except (TypeError, ValueError) as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
        if parsed.path == "/api/chat":
            result = RUNTIME.chat(str(body.get("message", "")))
            return _json(self, 200 if result.get("ok") else 400, result)
        return _json(self, 404, {"ok": False, "error": "not_found"})

    def _serve(self, path: Path):
        try:
            resolved = path.resolve(strict=True)
        except FileNotFoundError:
            return _json(self, 404, {"ok": False, "error": "asset_not_found"})
        allowed = (WEB.resolve(), ASSETS.resolve())
        if not any(resolved == root or root in resolved.parents for root in allowed):
            return _json(self, 403, {"ok": False, "error": "forbidden"})
        raw = resolved.read_bytes()
        ctype = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the ZoeOS v0.8.2 visual shell")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    httpd = ThreadingHTTPServer((args.host, args.port), ZoeHandler)
    print(f"ZoeOS visual shell: http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
