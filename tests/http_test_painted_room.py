"""Local, read-only HTTP integration checks. No browser or provider calls."""
import hashlib
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from zoeos_ui.server import ZoeHandler  # noqa: E402


def main():
    routes = {
        "/": b'id="pauseMotionBtn"',
        "/web/app.js": b"speech-replacement",
        "/web/integrated-rig.js": b"v0.4.2",
        "/web/presence-layout.js": b"ZoePresenceLayout",
        "/web/rig.js": b"ZoeStartLegacyRig",
        "/web/rig-status.js": b"ZoeLocomotionState",
        "/web/zoecode.js": b"zoecodePanel",
        "/web/voice-attachments.js": b"attachment_commit",
        "/web/persistent-presence.css": b"presence-overlay",
        "/web/voice-attachments.css": b"chat-attachment",
        "/web/room-navigation.js": b"ZoeRoomNavigation",
        "/web/room-motion.js": b"ZoeRoomMotion",
        "/web/gait-pose.js": b"ZoeGaitPose",
        "/web/character-renderer.js": b"ZoeCharacter",
        "/assets/zoe-turnaround.png": b"\x89PNG\r\n\x1a\n",
        "/api/health": b'"zoeos-ui"',
        "/api/state": b'"avatar"',
    }
    server = ThreadingHTTPServer(("127.0.0.1", 0), ZoeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for route, expected in routes.items():
            with urlopen(f"http://127.0.0.1:{server.server_port}{route}", timeout=5) as response:
                assert response.status == 200, route
                data = response.read()
                assert expected in data, route
                if route.endswith(".png"):
                    assert response.headers.get_content_type() == "image/png"
                    assert hashlib.sha256(data).digest() == hashlib.sha256((ROOT / "zoeos_ui/assets/zoe-turnaround.png").read_bytes()).digest()
        print(json.dumps({"local_http_routes": len(routes), "passed": len(routes), "failed": 0, "browser_verified": False}))
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


if __name__ == "__main__":
    main()
