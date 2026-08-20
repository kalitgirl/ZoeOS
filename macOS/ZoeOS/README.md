# ZoeOS native macOS Xcode shell

Open this file in Xcode:

`macOS/ZoeOS/ZoeOS.xcodeproj`

The macOS app is a native SwiftUI shell around the existing ZoeOS local runtime. It starts `run_zoeos.py`, waits for the local backend on `127.0.0.1:8765`, and displays ZoeOS inside a native `WKWebView`.

## First run

1. Install Python 3.10 or newer and make sure `python3` is available in Terminal.
2. Open `ZoeOS.xcodeproj` in Xcode.
3. Select the **ZoeOS** scheme and **My Mac**.
4. Press Run.

The shared Xcode scheme sets `ZOEOS_REPO_PATH` to the repository root automatically. If you move the Xcode project outside the ZoeOS repository, set `ZOEOS_REPO_PATH` in **Product → Scheme → Edit Scheme → Run → Arguments → Environment Variables**.

## Architecture

The Xcode app does not duplicate the Cognitive Core, skills, voice, animation, or ZoeForge logic. Those remain in the existing ZoeOS Python runtime so the native shell and browser shell use the same brain and execution truth.

The app sandbox is intentionally disabled in this development target because the shell needs to launch the local Python runtime. Sandboxing can be revisited when the backend is bundled as a signed helper/service.
